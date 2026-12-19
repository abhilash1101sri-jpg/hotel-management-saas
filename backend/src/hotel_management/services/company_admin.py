from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from hotel_management.db.company_admin_repositories import CompanyAdminRepository
from hotel_management.db.models import (
    Company,
    Facility,
    Property,
    Room,
    RoomRateCalendar,
    RoomRatePlan,
    RoomType,
)
from hotel_management.db.tenant import TenantDatabase


class InvalidPropertyTimezone(Exception):
    pass


class InvalidRoomTypeCapacity(Exception):
    pass


class CompanyAdminService:
    def __init__(self, database: TenantDatabase) -> None:
        self._repository = CompanyAdminRepository(database)

    @staticmethod
    def _validate_timezone(timezone: str) -> None:
        try:
            ZoneInfo(timezone)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise InvalidPropertyTimezone from exc

    async def get_company(self) -> Company | None:
        return await self._repository.get_company()

    async def update_company(self, values: dict[str, Any]) -> Company | None:
        return await self._repository.update_company(values)

    async def list_properties(self) -> list[Property]:
        return await self._repository.list_properties()

    async def create_property(self, values: dict[str, Any]) -> Property:
        self._validate_timezone(str(values["timezone"]))
        return await self._repository.create_property(values)

    async def update_property(
        self, property_id: UUID, values: dict[str, Any]
    ) -> Property | None:
        if "timezone" in values:
            self._validate_timezone(str(values["timezone"]))
        return await self._repository.update_property(property_id, values)

    async def get_property(self, property_id: UUID) -> Property | None:
        return await self._repository.get_property(property_id)

    async def list_room_types(self, property_id: UUID) -> list[RoomType]:
        return await self._repository.list_room_types(property_id)

    async def create_room_type(
        self, property_id: UUID, values: dict[str, Any]
    ) -> RoomType | None:
        return await self._repository.create_room_type(property_id, values)

    async def update_room_type(
        self, property_id: UUID, room_type_id: UUID, values: dict[str, Any]
    ) -> RoomType | None:
        room_type = await self._repository.get_room_type(room_type_id)
        if room_type is None or room_type.property_id != property_id:
            return None
        base_occupancy = values.get("base_occupancy", room_type.base_occupancy)
        max_occupancy = values.get("max_occupancy", room_type.max_occupancy)
        if max_occupancy < base_occupancy:
            raise InvalidRoomTypeCapacity
        return await self._repository.update_room_type(property_id, room_type_id, values)

    async def list_rooms(self, property_id: UUID) -> list[Room]:
        return await self._repository.list_rooms(property_id)

    async def room_type_dashboard(self, property_id: UUID) -> dict[str, Any] | None:
        property_record = await self._repository.get_property(property_id)
        if property_record is None:
            return None
        as_of_date = datetime.now(UTC).astimezone(ZoneInfo(property_record.timezone)).date()
        items = await self._repository.room_type_dashboard(property_id, as_of_date)
        if items is None:
            return None
        return {"property_id": property_id, "as_of_date": as_of_date, "items": items}

    async def room_type_revenue(self, property_id: UUID) -> dict[str, Any] | None:
        revenue = await self._repository.room_type_revenue(property_id)
        if revenue is None:
            return None
        return {"property_id": property_id, **revenue}

    async def create_room(self, property_id: UUID, values: dict[str, Any]) -> Room | None:
        return await self._repository.create_room(property_id, values)

    async def update_room(
        self, property_id: UUID, room_id: UUID, values: dict[str, Any]
    ) -> Room | None:
        return await self._repository.update_room(property_id, room_id, values)

    async def list_facilities(self) -> list[Facility]:
        return await self._repository.list_facilities()

    async def create_facility(self, values: dict[str, Any]) -> Facility:
        return await self._repository.create_facility(values)

    async def update_facility(
        self, facility_id: UUID, values: dict[str, Any]
    ) -> Facility | None:
        return await self._repository.update_facility(facility_id, values)

    async def list_property_facilities(
        self, property_id: UUID
    ) -> list[tuple[Facility, dict[str, Any]]]:
        return await self._repository.list_property_facilities(property_id)

    async def assign_facility(
        self, property_id: UUID, facility_id: UUID, details: dict[str, str]
    ) -> bool:
        return await self._repository.assign_facility(property_id, facility_id, details)

    async def unassign_facility(self, property_id: UUID, facility_id: UUID) -> bool:
        return await self._repository.unassign_facility(property_id, facility_id)

    async def list_rate_plans(self) -> list[RoomRatePlan]:
        return await self._repository.list_rate_plans()

    async def create_rate_plan(self, values: dict[str, Any]) -> RoomRatePlan | None:
        return await self._repository.create_rate_plan(values)

    async def update_rate_plan(
        self, rate_plan_id: UUID, values: dict[str, Any]
    ) -> RoomRatePlan | None:
        return await self._repository.update_rate_plan(rate_plan_id, values)

    async def list_rate_calendar(self, rate_plan_id: UUID) -> list[RoomRateCalendar] | None:
        return await self._repository.list_rate_calendar(rate_plan_id)

    async def set_rate_calendar(
        self, rate_plan_id: UUID, stay_date: date, values: dict[str, Any]
    ) -> RoomRateCalendar | None:
        return await self._repository.set_rate_calendar(rate_plan_id, stay_date, values)
