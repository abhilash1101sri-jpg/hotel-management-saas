import hashlib
import json
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from hotel_management.db.front_desk_repositories import FrontDeskRepository
from hotel_management.db.models import (
    Booking,
    GuestCharge,
    HousekeepingTask,
    MaintenanceWorkOrder,
)
from hotel_management.db.tenant import TenantDatabase
from hotel_management.services.booking_engine import (
    BookingEngine,
    BookingNotFound,
    InvalidBookingTransition,
)

_CENT = Decimal("0.01")


class FrontDeskNotFound(Exception):
    pass


class FrontDeskConflict(Exception):
    pass


class FrontDeskRoomNotReady(Exception):
    pass


class FrontDeskAssigneeNotAllowed(Exception):
    pass


class FrontDeskIdempotencyConflict(Exception):
    pass


class FrontDeskService:
    def __init__(self, database: TenantDatabase) -> None:
        self._database = database
        self._repository = FrontDeskRepository(database)

    async def capabilities(self) -> list[str]:
        return await self._repository.get_capabilities()

    @staticmethod
    def _fingerprint(value: dict[str, Any]) -> str:
        payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    @staticmethod
    def _operation(
        booking: Booking,
        rooms: list[tuple[Any, Any, Any, Any]],
        task_ids: list[UUID] | None = None,
    ) -> dict[str, Any]:
        return {
            "booking_id": booking.id,
            "booking_code": booking.booking_code,
            "status": booking.status.upper(),
            "room_numbers": [room.room_number for _, _, room, _ in rooms],
            "housekeeping_task_ids": task_ids or [],
        }

    async def arrivals(
        self, property_id: UUID, arrival_date: date | None = None
    ) -> tuple[date, list[dict[str, Any]]]:
        property_record = await self._repository.get_property(property_id)
        if property_record is None:
            raise FrontDeskNotFound
        local_date = arrival_date or datetime.now(ZoneInfo(property_record.timezone)).date()
        items = await self._repository.list_arrivals(property_id, local_date)
        if items is None:
            raise FrontDeskNotFound
        return local_date, items

    async def available_rooms(self, booking_id: UUID) -> list[dict[str, Any]]:
        booking = await self._repository.get_booking(booking_id)
        if booking is None:
            raise FrontDeskNotFound
        if booking.status != "confirmed":
            raise FrontDeskConflict("Only confirmed bookings can be room-assigned.")
        rooms = await self._repository.available_rooms(booking_id)
        if rooms is None:
            raise FrontDeskNotFound
        return rooms

    async def list_rooms(self, property_id: UUID) -> list[dict[str, Any]]:
        rooms = await self._repository.list_rooms(property_id)
        if rooms is None:
            raise FrontDeskNotFound
        return rooms

    async def assign_room(self, booking_id: UUID, room_id: UUID) -> dict[str, Any]:
        try:
            found = await self._repository.assign_room(booking_id, room_id)
        except ValueError as exc:
            raise FrontDeskRoomNotReady(str(exc)) from exc
        if not found:
            raise FrontDeskNotFound
        booking = await self._repository.get_booking(booking_id)
        rooms = await self._repository.list_booking_rooms(booking_id)
        if booking is None or not rooms:
            raise FrontDeskNotFound
        return self._operation(booking, rooms)

    async def check_in(self, booking_id: UUID, notes: str | None) -> dict[str, Any]:
        booking = await self._repository.get_booking(booking_id, lock=True)
        if booking is None:
            raise FrontDeskNotFound
        if booking.status != "confirmed":
            raise FrontDeskConflict("Only confirmed bookings can be checked in.")
        property_record = await self._repository.get_property(booking.property_id)
        if property_record is None:
            raise FrontDeskNotFound
        local_date = datetime.now(ZoneInfo(property_record.timezone)).date()
        if not booking.check_in <= local_date < booking.check_out:
            raise FrontDeskConflict("The booking is not within its scheduled stay dates.")
        rooms = await self._repository.list_booking_rooms(booking_id, lock=True)
        if not rooms:
            raise FrontDeskNotFound
        if any(
            room.operational_status != "active"
            or room.housekeeping_status != "ready"
            or allocation.status != "confirmed"
            for _, allocation, room, _ in rooms
        ):
            raise FrontDeskRoomNotReady(
                "Every assigned room must be operational and housekeeping-ready."
            )
        try:
            await BookingEngine(self._database).transition(booking_id, "checked_in", notes)
        except BookingNotFound as exc:
            raise FrontDeskNotFound from exc
        except InvalidBookingTransition as exc:
            raise FrontDeskConflict from exc
        await self._repository.add_checkin_record(booking, rooms, notes)
        return self._operation(booking, rooms)

    async def check_out(self, booking_id: UUID, notes: str | None) -> dict[str, Any]:
        booking = await self._repository.get_booking(booking_id, lock=True)
        if booking is None:
            raise FrontDeskNotFound
        if booking.status != "checked_in":
            raise FrontDeskConflict("Only checked-in bookings can be checked out.")
        outstanding_balance = await BookingEngine(self._database).outstanding_balance(booking)
        if outstanding_balance > 0:
            raise FrontDeskConflict(
                "Cannot check out while an outstanding balance of "
                f"{outstanding_balance:.2f} {booking.currency} remains."
            )
        rooms = await self._repository.list_booking_rooms(booking_id, lock=True)
        if not rooms:
            raise FrontDeskNotFound
        try:
            await BookingEngine(self._database).transition(booking_id, "checked_out", notes)
        except BookingNotFound as exc:
            raise FrontDeskNotFound from exc
        except InvalidBookingTransition as exc:
            raise FrontDeskConflict from exc
        tasks = await self._repository.checkout_and_create_tasks(booking, rooms, notes)
        return self._operation(booking, rooms, [task.id for task in tasks])

    async def list_charges(self, booking_id: UUID) -> list[GuestCharge]:
        charges = await self._repository.list_guest_charges(booking_id)
        if charges is None:
            raise FrontDeskNotFound
        return charges

    async def add_charge(
        self,
        *,
        booking_id: UUID,
        charge_code: str,
        description: str,
        quantity: Decimal,
        unit_amount: Decimal,
        idempotency_key: str,
    ) -> GuestCharge:
        if not idempotency_key.strip():
            raise ValueError("An idempotency key is required.")
        await self._repository.lock_charge_key(idempotency_key)
        fingerprint = self._fingerprint(
            {
                "booking_id": booking_id,
                "charge_code": charge_code,
                "description": description,
                "quantity": quantity,
                "unit_amount": unit_amount,
            }
        )
        previous = await self._repository.get_charge_by_idempotency_key(idempotency_key)
        if previous is not None:
            if previous.idempotency_fingerprint != fingerprint:
                raise FrontDeskIdempotencyConflict
            return previous
        booking = await self._repository.get_booking(booking_id, lock=True)
        if booking is None:
            raise FrontDeskNotFound
        if booking.status != "checked_in":
            raise FrontDeskConflict("Additional charges can only be posted during a stay.")
        property_record = await self._repository.get_property(booking.property_id)
        if property_record is None:
            raise FrontDeskNotFound
        subtotal = (quantity * unit_amount).quantize(_CENT, rounding=ROUND_HALF_UP)
        tax_amount = (subtotal * property_record.tax_rate / Decimal("100")).quantize(
            _CENT, rounding=ROUND_HALF_UP
        )
        return await self._repository.create_guest_charge(
            booking,
            charge_code=charge_code,
            description=description,
            quantity=quantity,
            unit_amount=unit_amount,
            tax_amount=tax_amount,
            tax_rate=property_record.tax_rate,
            idempotency_key=idempotency_key,
            fingerprint=fingerprint,
        )

    async def list_assignees(self, permission_code: str) -> list[dict[str, Any]]:
        return await self._repository.list_assignees(permission_code)

    async def list_assigned_tasks(self) -> list[dict[str, Any]]:
        return await self._repository.list_assigned_tasks(self._database.context.user_id)

    async def list_housekeeping(
        self, property_id: UUID, status: str | None
    ) -> list[dict[str, Any]]:
        tasks = await self._repository.list_housekeeping(property_id, status)
        if tasks is None:
            raise FrontDeskNotFound
        return tasks

    async def create_housekeeping_task(
        self,
        *,
        property_id: UUID,
        room_id: UUID,
        priority: str,
        instructions: str | None,
    ) -> dict[str, Any]:
        try:
            task = await self._repository.create_housekeeping_task(
                property_id=property_id,
                room_id=room_id,
                priority=priority,
                instructions=instructions,
            )
        except ValueError as exc:
            raise FrontDeskConflict(str(exc)) from exc
        if task is None:
            raise FrontDeskNotFound
        return await self._housekeeping_task_data(task)

    async def assign_housekeeping(self, task_id: UUID, user_id: UUID) -> dict[str, Any]:
        try:
            task = await self._repository.assign_housekeeping(task_id, user_id)
        except PermissionError as exc:
            raise FrontDeskAssigneeNotAllowed from exc
        except ValueError as exc:
            raise FrontDeskConflict(str(exc)) from exc
        if task is None:
            raise FrontDeskNotFound
        return await self._housekeeping_task_data(task)

    async def transition_housekeeping(
        self,
        task_id: UUID,
        status: str,
        reason: str | None,
        *,
        assigned_user_id: UUID | None = None,
    ) -> dict[str, Any]:
        try:
            task = await self._repository.transition_housekeeping(
                task_id, status, reason, assigned_user_id=assigned_user_id
            )
        except ValueError as exc:
            raise FrontDeskConflict(str(exc)) from exc
        if task is None:
            raise FrontDeskNotFound
        return await self._housekeeping_task_data(task)

    async def _housekeeping_task_data(self, task: HousekeepingTask) -> dict[str, Any]:
        tasks = await self._repository.list_housekeeping(task.property_id)
        if tasks is None:
            raise FrontDeskNotFound
        for item in tasks:
            if item["id"] == task.id:
                return item
        raise FrontDeskNotFound

    async def list_maintenance(self, property_id: UUID, status: str | None) -> list[dict[str, Any]]:
        orders = await self._repository.list_maintenance(property_id, status)
        if orders is None:
            raise FrontDeskNotFound
        return orders

    async def create_maintenance_work_order(
        self,
        *,
        property_id: UUID,
        room_id: UUID,
        title: str,
        description: str,
        priority: str,
    ) -> dict[str, Any]:
        try:
            order = await self._repository.create_maintenance_work_order(
                property_id=property_id,
                room_id=room_id,
                title=title,
                description=description,
                priority=priority,
            )
        except ValueError as exc:
            raise FrontDeskConflict(str(exc)) from exc
        if order is None:
            raise FrontDeskNotFound
        return await self._maintenance_data(order)

    async def assign_maintenance(self, order_id: UUID, user_id: UUID) -> dict[str, Any]:
        try:
            order = await self._repository.assign_maintenance(order_id, user_id)
        except PermissionError as exc:
            raise FrontDeskAssigneeNotAllowed from exc
        except ValueError as exc:
            raise FrontDeskConflict(str(exc)) from exc
        if order is None:
            raise FrontDeskNotFound
        return await self._maintenance_data(order)

    async def transition_maintenance(
        self,
        order_id: UUID,
        status: str,
        reason: str | None,
        *,
        assigned_user_id: UUID | None = None,
    ) -> dict[str, Any]:
        try:
            order = await self._repository.transition_maintenance(
                order_id, status, reason, assigned_user_id=assigned_user_id
            )
        except ValueError as exc:
            raise FrontDeskConflict(str(exc)) from exc
        if order is None:
            raise FrontDeskNotFound
        return await self._maintenance_data(order)

    async def _maintenance_data(self, order: MaintenanceWorkOrder) -> dict[str, Any]:
        orders = await self._repository.list_maintenance(order.property_id)
        if orders is None:
            raise FrontDeskNotFound
        for item in orders:
            if item["id"] == order.id:
                return item
        raise FrontDeskNotFound
