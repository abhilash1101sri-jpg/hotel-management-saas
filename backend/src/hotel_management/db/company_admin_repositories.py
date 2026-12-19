from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, func, or_, select

from hotel_management.db.models import (
    AuditLog,
    BookingRoom,
    Company,
    Facility,
    GuestLedgerEntry,
    Property,
    PropertyFacility,
    Room,
    RoomAllocation,
    RoomRateCalendar,
    RoomRatePlan,
    RoomType,
)
from hotel_management.db.tenant import TenantDatabase


class CompanyAdminRepository:
    def __init__(self, database: TenantDatabase) -> None:
        self._database = database
        self._session = database.session
        self._tenant_id = database.context.tenant_id
        self._user_id = database.context.user_id

    def _audit(self, action: str, entity_type: str, entity_id: UUID) -> None:
        self._session.add(
            AuditLog(
                tenant_id=self._tenant_id,
                actor_user_id=self._user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                created_by_user_id=self._user_id,
                updated_by_user_id=self._user_id,
            )
        )

    async def get_company(self) -> Company | None:
        company_id = self._database.context.company_id
        if company_id is None:
            return None
        return await self._session.scalar(
            select(Company).where(
                Company.id == company_id,
                Company.tenant_id == self._tenant_id,
            )
        )

    async def update_company(self, values: dict[str, Any]) -> Company | None:
        company = await self.get_company()
        if company is None:
            return None
        for key, value in values.items():
            setattr(company, key, value)
        company.updated_by_user_id = self._user_id
        self._audit("company.profile_updated", "company", company.id)
        await self._session.flush()
        return company

    async def list_properties(self) -> list[Property]:
        result = await self._session.scalars(
            select(Property)
            .where(
                Property.tenant_id == self._tenant_id,
                Property.company_id == self._database.context.company_id,
            )
            .order_by(Property.name, Property.id)
        )
        return list(result)

    async def get_property(self, property_id: UUID) -> Property | None:
        return await self._session.scalar(
            select(Property).where(
                Property.id == property_id,
                Property.tenant_id == self._tenant_id,
                Property.company_id == self._database.context.company_id,
            )
        )

    async def create_property(self, values: dict[str, Any]) -> Property:
        property_record = Property(
            **values,
            tenant_id=self._tenant_id,
            company_id=self._database.context.company_id,
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        self._session.add(property_record)
        await self._session.flush()
        self._audit("company.property_created", "property", property_record.id)
        return property_record

    async def update_property(
        self, property_id: UUID, values: dict[str, Any]
    ) -> Property | None:
        property_record = await self.get_property(property_id)
        if property_record is None:
            return None
        for key, value in values.items():
            setattr(property_record, key, value)
        property_record.updated_by_user_id = self._user_id
        self._audit("company.property_updated", "property", property_record.id)
        await self._session.flush()
        return property_record

    async def list_room_types(self, property_id: UUID) -> list[RoomType]:
        result = await self._session.scalars(
            select(RoomType)
            .where(
                RoomType.tenant_id == self._tenant_id,
                RoomType.property_id == property_id,
            )
            .order_by(RoomType.name, RoomType.id)
        )
        return list(result)

    async def get_room_type(self, room_type_id: UUID) -> RoomType | None:
        return await self._session.scalar(
            select(RoomType).where(
                RoomType.id == room_type_id,
                RoomType.tenant_id == self._tenant_id,
            )
        )

    async def create_room_type(self, property_id: UUID, values: dict[str, Any]) -> RoomType | None:
        if await self.get_property(property_id) is None:
            return None
        room_type = RoomType(
            **values,
            tenant_id=self._tenant_id,
            property_id=property_id,
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        self._session.add(room_type)
        await self._session.flush()
        self._audit("company.room_type_created", "room_type", room_type.id)
        return room_type

    async def update_room_type(
        self, property_id: UUID, room_type_id: UUID, values: dict[str, Any]
    ) -> RoomType | None:
        room_type = await self._session.scalar(
            select(RoomType).where(
                RoomType.id == room_type_id,
                RoomType.property_id == property_id,
                RoomType.tenant_id == self._tenant_id,
            )
        )
        if room_type is None:
            return None
        for key, value in values.items():
            setattr(room_type, key, value)
        room_type.updated_by_user_id = self._user_id
        self._audit("company.room_type_updated", "room_type", room_type.id)
        await self._session.flush()
        return room_type

    async def list_rooms(self, property_id: UUID) -> list[Room]:
        result = await self._session.scalars(
            select(Room)
            .where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == property_id,
            )
            .order_by(Room.room_number, Room.id)
        )
        return list(result)

    async def room_type_dashboard(
        self, property_id: UUID, as_of_date: date
    ) -> list[dict[str, Any]] | None:
        if await self.get_property(property_id) is None:
            return None

        room_counts = (
            await self._session.execute(
                select(
                    RoomType.id.label("room_type_id"),
                    RoomType.name.label("room_type_name"),
                    func.count(Room.id).label("total_rooms"),
                    func.count(Room.id)
                    .filter(Room.operational_status == "active")
                    .label("active_rooms"),
                    func.count(Room.id)
                    .filter(Room.operational_status == "out_of_service")
                    .label("out_of_service_rooms"),
                    func.count(Room.id)
                    .filter(Room.operational_status == "maintenance")
                    .label("maintenance_rooms"),
                    func.count(Room.id)
                    .filter(
                        and_(
                            Room.operational_status == "active",
                            Room.housekeeping_status == "dirty",
                        )
                    )
                    .label("dirty_rooms"),
                    func.count(Room.id)
                    .filter(
                        and_(
                            Room.operational_status == "active",
                            Room.housekeeping_status == "cleaning",
                        )
                    )
                    .label("cleaning_rooms"),
                )
                .outerjoin(
                    Room,
                    and_(
                        Room.tenant_id == RoomType.tenant_id,
                        Room.property_id == RoomType.property_id,
                        Room.room_type_id == RoomType.id,
                    ),
                )
                .where(
                    RoomType.tenant_id == self._tenant_id,
                    RoomType.property_id == property_id,
                )
                .group_by(RoomType.id, RoomType.name)
                .order_by(RoomType.name, RoomType.id)
            )
        ).mappings()

        active_allocations = or_(
            RoomAllocation.status.in_(("confirmed", "checked_in")),
            and_(
                RoomAllocation.status == "held",
                RoomAllocation.hold_expires_at > func.now(),
            ),
        )
        allocations = (
            await self._session.execute(
                select(
                    RoomAllocation.room_type_id,
                    func.count(RoomAllocation.id)
                    .filter(RoomAllocation.status == "checked_in")
                    .label("occupied_rooms"),
                    func.count(RoomAllocation.id)
                    .filter(RoomAllocation.status.in_(("held", "confirmed")))
                    .label("reserved_rooms"),
                )
                .where(
                    RoomAllocation.tenant_id == self._tenant_id,
                    RoomAllocation.property_id == property_id,
                    RoomAllocation.check_in <= as_of_date,
                    RoomAllocation.check_out > as_of_date,
                    active_allocations,
                )
                .group_by(RoomAllocation.room_type_id)
            )
        ).mappings()
        allocation_counts = {
            row["room_type_id"]: {
                "occupied_rooms": row["occupied_rooms"],
                "reserved_rooms": row["reserved_rooms"],
            }
            for row in allocations
        }

        occupied_room = (
            select(RoomAllocation.id)
            .where(
                RoomAllocation.tenant_id == self._tenant_id,
                RoomAllocation.property_id == property_id,
                RoomAllocation.room_id == Room.id,
                RoomAllocation.check_in <= as_of_date,
                RoomAllocation.check_out > as_of_date,
                active_allocations,
            )
            .exists()
        )
        available = (
            await self._session.execute(
                select(Room.room_type_id, func.count(Room.id).label("available_rooms"))
                .where(
                    Room.tenant_id == self._tenant_id,
                    Room.property_id == property_id,
                    Room.operational_status == "active",
                    Room.housekeeping_status == "ready",
                    ~occupied_room,
                )
                .group_by(Room.room_type_id)
            )
        ).mappings()
        available_counts = {row["room_type_id"]: row["available_rooms"] for row in available}

        items = []
        for row in room_counts:
            counts = allocation_counts.get(row["room_type_id"], {})
            occupied = counts.get("occupied_rooms", 0)
            total = row["total_rooms"]
            items.append(
                {
                    "room_type_id": row["room_type_id"],
                    "room_type_name": row["room_type_name"],
                    "total_rooms": row["total_rooms"],
                    "active_rooms": row["active_rooms"],
                    "out_of_service_rooms": row["out_of_service_rooms"],
                    "maintenance_rooms": row["maintenance_rooms"],
                    "dirty_rooms": row["dirty_rooms"],
                    "cleaning_rooms": row["cleaning_rooms"],
                    "available_rooms": available_counts.get(row["room_type_id"], 0),
                    "occupied_rooms": occupied,
                    "reserved_rooms": counts.get("reserved_rooms", 0),
                    "occupancy_percent": (
                        (Decimal(occupied) * Decimal("100") / Decimal(total)).quantize(
                            Decimal("0.01")
                        )
                        if total
                        else Decimal("0.00")
                    ),
                }
            )
        return items

    async def room_type_revenue(
        self, property_id: UUID
    ) -> dict[str, Any] | None:
        property_record = await self.get_property(property_id)
        if property_record is None:
            return None
        today = datetime.now(UTC).astimezone(ZoneInfo(property_record.timezone)).date()
        from_date = today - timedelta(days=29)
        timezone = ZoneInfo(property_record.timezone)
        lower = datetime.combine(from_date, time.min, tzinfo=timezone).astimezone(UTC)
        upper = datetime.combine(today + timedelta(days=1), time.min, tzinfo=timezone).astimezone(
            UTC
        )
        rows = (
            await self._session.execute(
                select(
                    BookingRoom.room_type_id,
                    GuestLedgerEntry.currency,
                    func.sum(
                        case(
                            (GuestLedgerEntry.side == "debit", GuestLedgerEntry.amount),
                            else_=-GuestLedgerEntry.amount,
                        )
                    ).label("amount"),
                )
                .join(
                    BookingRoom,
                    and_(
                        BookingRoom.tenant_id == GuestLedgerEntry.tenant_id,
                        BookingRoom.id == GuestLedgerEntry.booking_room_id,
                    ),
                )
                .where(
                    GuestLedgerEntry.tenant_id == self._tenant_id,
                    GuestLedgerEntry.property_id == property_id,
                    GuestLedgerEntry.booking_room_id.is_not(None),
                    GuestLedgerEntry.occurred_at >= lower,
                    GuestLedgerEntry.occurred_at < upper,
                    BookingRoom.tenant_id == self._tenant_id,
                    BookingRoom.property_id == property_id,
                )
                .group_by(BookingRoom.room_type_id, GuestLedgerEntry.currency)
                .order_by(BookingRoom.room_type_id, GuestLedgerEntry.currency)
            )
        ).mappings()
        return {
            "from_date": from_date,
            "through_date": today,
            "items": [dict(row) for row in rows],
        }

    async def get_room(self, property_id: UUID, room_id: UUID) -> Room | None:
        return await self._session.scalar(
            select(Room).where(
                Room.id == room_id,
                Room.property_id == property_id,
                Room.tenant_id == self._tenant_id,
            )
        )

    async def create_room(self, property_id: UUID, values: dict[str, Any]) -> Room | None:
        if await self.get_property(property_id) is None:
            return None
        room_type = await self._session.scalar(
            select(RoomType).where(
                RoomType.id == values["room_type_id"],
                RoomType.property_id == property_id,
                RoomType.tenant_id == self._tenant_id,
            )
        )
        if room_type is None:
            return None
        room = Room(
            **values,
            tenant_id=self._tenant_id,
            property_id=property_id,
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        self._session.add(room)
        await self._session.flush()
        self._audit("company.room_created", "room", room.id)
        return room

    async def update_room(
        self, property_id: UUID, room_id: UUID, values: dict[str, Any]
    ) -> Room | None:
        room = await self.get_room(property_id, room_id)
        if room is None:
            return None
        if "room_type_id" in values:
            room_type = await self._session.scalar(
                select(RoomType).where(
                    RoomType.id == values["room_type_id"],
                    RoomType.property_id == property_id,
                    RoomType.tenant_id == self._tenant_id,
                )
            )
            if room_type is None:
                return None
        for key, value in values.items():
            setattr(room, key, value)
        room.updated_by_user_id = self._user_id
        self._audit("company.room_updated", "room", room.id)
        await self._session.flush()
        return room

    async def list_facilities(self) -> list[Facility]:
        result = await self._session.scalars(
            select(Facility)
            .where(Facility.tenant_id == self._tenant_id)
            .order_by(Facility.name, Facility.id)
        )
        return list(result)

    async def get_facility(self, facility_id: UUID) -> Facility | None:
        return await self._session.scalar(
            select(Facility).where(
                Facility.id == facility_id,
                Facility.tenant_id == self._tenant_id,
            )
        )

    async def create_facility(self, values: dict[str, Any]) -> Facility:
        facility = Facility(
            **values,
            tenant_id=self._tenant_id,
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        self._session.add(facility)
        await self._session.flush()
        self._audit("company.facility_created", "facility", facility.id)
        return facility

    async def update_facility(
        self, facility_id: UUID, values: dict[str, Any]
    ) -> Facility | None:
        facility = await self.get_facility(facility_id)
        if facility is None:
            return None
        for key, value in values.items():
            setattr(facility, key, value)
        facility.updated_by_user_id = self._user_id
        self._audit("company.facility_updated", "facility", facility.id)
        await self._session.flush()
        return facility

    async def list_property_facilities(
        self, property_id: UUID
    ) -> list[tuple[Facility, dict[str, Any]]]:
        if await self.get_property(property_id) is None:
            return []
        result = await self._session.execute(
            select(Facility, PropertyFacility.details)
            .join(
                PropertyFacility,
                (PropertyFacility.tenant_id == Facility.tenant_id)
                & (PropertyFacility.facility_id == Facility.id),
            )
            .where(
                Facility.tenant_id == self._tenant_id,
                PropertyFacility.property_id == property_id,
            )
            .order_by(Facility.name, Facility.id)
        )
        return [(facility, details) for facility, details in result]

    async def assign_facility(
        self, property_id: UUID, facility_id: UUID, details: dict[str, str]
    ) -> bool:
        if (
            await self.get_property(property_id) is None
            or await self.get_facility(facility_id) is None
        ):
            return False
        link = await self._session.get(
            PropertyFacility,
            {
                "tenant_id": self._tenant_id,
                "property_id": property_id,
                "facility_id": facility_id,
            },
        )
        if link is None:
            link = PropertyFacility(
                tenant_id=self._tenant_id,
                property_id=property_id,
                facility_id=facility_id,
                details=details,
                created_by_user_id=self._user_id,
            )
            self._session.add(link)
        else:
            link.details = details
        self._audit("company.facility_assigned", "property", property_id)
        await self._session.flush()
        return True

    async def unassign_facility(self, property_id: UUID, facility_id: UUID) -> bool:
        link = await self._session.get(
            PropertyFacility,
            {
                "tenant_id": self._tenant_id,
                "property_id": property_id,
                "facility_id": facility_id,
            },
        )
        if link is None or await self.get_property(property_id) is None:
            return False
        await self._session.delete(link)
        self._audit("company.facility_unassigned", "property", property_id)
        await self._session.flush()
        return True

    async def list_rate_plans(self) -> list[RoomRatePlan]:
        result = await self._session.scalars(
            select(RoomRatePlan)
            .where(RoomRatePlan.tenant_id == self._tenant_id)
            .order_by(RoomRatePlan.name, RoomRatePlan.id)
        )
        return list(result)

    async def get_rate_plan(self, rate_plan_id: UUID) -> RoomRatePlan | None:
        return await self._session.scalar(
            select(RoomRatePlan).where(
                RoomRatePlan.id == rate_plan_id,
                RoomRatePlan.tenant_id == self._tenant_id,
            )
        )

    async def create_rate_plan(self, values: dict[str, Any]) -> RoomRatePlan | None:
        room_type = await self.get_room_type(values["room_type_id"])
        if room_type is None:
            return None
        rate_plan = RoomRatePlan(
            **values,
            tenant_id=self._tenant_id,
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        self._session.add(rate_plan)
        await self._session.flush()
        self._audit("company.rate_plan_created", "room_rate_plan", rate_plan.id)
        return rate_plan

    async def update_rate_plan(
        self, rate_plan_id: UUID, values: dict[str, Any]
    ) -> RoomRatePlan | None:
        rate_plan = await self.get_rate_plan(rate_plan_id)
        if rate_plan is None:
            return None
        for key, value in values.items():
            setattr(rate_plan, key, value)
        rate_plan.updated_by_user_id = self._user_id
        self._audit("company.rate_plan_updated", "room_rate_plan", rate_plan.id)
        await self._session.flush()
        return rate_plan

    async def list_rate_calendar(self, rate_plan_id: UUID) -> list[RoomRateCalendar] | None:
        if await self.get_rate_plan(rate_plan_id) is None:
            return None
        result = await self._session.scalars(
            select(RoomRateCalendar)
            .where(
                RoomRateCalendar.tenant_id == self._tenant_id,
                RoomRateCalendar.room_rate_plan_id == rate_plan_id,
            )
            .order_by(RoomRateCalendar.stay_date)
        )
        return list(result)

    async def set_rate_calendar(
        self,
        rate_plan_id: UUID,
        stay_date: date,
        values: dict[str, Any],
    ) -> RoomRateCalendar | None:
        rate_plan = await self.get_rate_plan(rate_plan_id)
        if rate_plan is None:
            return None
        calendar = await self._session.scalar(
            select(RoomRateCalendar).where(
                RoomRateCalendar.tenant_id == self._tenant_id,
                RoomRateCalendar.room_rate_plan_id == rate_plan_id,
                RoomRateCalendar.stay_date == stay_date,
            )
        )
        if calendar is None:
            calendar = RoomRateCalendar(
                tenant_id=self._tenant_id,
                room_rate_plan_id=rate_plan_id,
                stay_date=stay_date,
                currency=rate_plan.currency,
                created_by_user_id=self._user_id,
                updated_by_user_id=self._user_id,
                **values,
            )
            self._session.add(calendar)
        else:
            for key, value in values.items():
                setattr(calendar, key, value)
            calendar.updated_by_user_id = self._user_id
        self._audit("company.rate_calendar_updated", "room_rate_plan", rate_plan_id)
        await self._session.flush()
        return calendar
