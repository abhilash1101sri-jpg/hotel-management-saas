from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import and_, exists, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.financial_ledger import post_ledger_entry
from hotel_management.db.models import (
    AuditLog,
    Booking,
    BookingRoom,
    CheckinRecord,
    CheckoutRecord,
    Guest,
    GuestCharge,
    HousekeepingTask,
    MaintenanceWorkOrder,
    Permission,
    Property,
    Role,
    RolePermission,
    Room,
    RoomAllocation,
    RoomType,
    User,
    UserMembership,
    UserRole,
)
from hotel_management.db.tenant import TenantDatabase


class FrontDeskRepository:
    def __init__(self, database: TenantDatabase) -> None:
        self._session: AsyncSession = database.session
        self._context = database.context
        self._tenant_id = database.context.tenant_id
        self._user_id = database.context.user_id

    def _audit(
        self,
        action: str,
        entity_type: str,
        entity_id: UUID,
        details: dict[str, Any],
    ) -> None:
        self._session.add(
            AuditLog(
                tenant_id=self._tenant_id,
                actor_user_id=self._user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                details=details,
                created_by_user_id=self._user_id,
                updated_by_user_id=self._user_id,
            )
        )

    async def lock_charge_key(self, key: str) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
            {"scope": f"{self._tenant_id}:frontdesk_charge:{key}"},
        )

    async def get_property(self, property_id: UUID) -> Property | None:
        return await self._session.scalar(
            select(Property).where(
                Property.tenant_id == self._tenant_id,
                Property.id == property_id,
            )
        )

    async def get_capabilities(self) -> list[str]:
        rows = await self._session.scalars(
            select(Permission.code)
            .join(
                RolePermission,
                (RolePermission.tenant_id == self._tenant_id)
                & (RolePermission.permission_id == Permission.id),
            )
            .join(
                UserRole,
                (UserRole.tenant_id == RolePermission.tenant_id)
                & (UserRole.role_id == RolePermission.role_id),
            )
            .join(
                UserMembership,
                (UserMembership.tenant_id == UserRole.tenant_id)
                & (UserMembership.user_id == UserRole.user_id),
            )
            .join(User, User.id == UserRole.user_id)
            .where(
                UserRole.tenant_id == self._tenant_id,
                UserRole.user_id == self._user_id,
                UserMembership.status == "active",
                User.status == "active",
                Permission.code.in_(
                    (
                        "frontdesk.read",
                        "frontdesk.manage",
                        "housekeeping.read",
                        "housekeeping.manage",
                        "housekeeping.task.update",
                        "maintenance.read",
                        "maintenance.manage",
                        "maintenance.task.update",
                    )
                ),
            )
            .distinct()
            .order_by(Permission.code)
        )
        return list(rows)

    async def get_booking(self, booking_id: UUID, *, lock: bool = False) -> Booking | None:
        statement = select(Booking).where(
            Booking.tenant_id == self._tenant_id,
            Booking.id == booking_id,
        )
        if lock:
            statement = statement.with_for_update()
        return await self._session.scalar(statement)

    async def list_booking_rooms(
        self, booking_id: UUID, *, lock: bool = False
    ) -> list[tuple[BookingRoom, RoomAllocation, Room, RoomType]]:
        statement = (
            select(BookingRoom, RoomAllocation, Room, RoomType)
            .join(
                RoomAllocation,
                (RoomAllocation.tenant_id == BookingRoom.tenant_id)
                & (RoomAllocation.booking_room_id == BookingRoom.id),
            )
            .join(
                Room,
                (Room.tenant_id == RoomAllocation.tenant_id) & (Room.id == RoomAllocation.room_id),
            )
            .join(
                RoomType,
                (RoomType.tenant_id == BookingRoom.tenant_id)
                & (RoomType.property_id == BookingRoom.property_id)
                & (RoomType.id == BookingRoom.room_type_id),
            )
            .where(
                BookingRoom.tenant_id == self._tenant_id,
                BookingRoom.booking_id == booking_id,
            )
            .order_by(BookingRoom.line_number)
        )
        if lock:
            statement = statement.with_for_update(of=(RoomAllocation, Room))
        result = await self._session.execute(statement)
        return list(result)

    async def list_arrivals(
        self, property_id: UUID, arrival_date: date
    ) -> list[dict[str, Any]] | None:
        if await self.get_property(property_id) is None:
            return None
        rows = await self._session.execute(
            select(Booking, Guest, BookingRoom, Room, RoomType)
            .join(
                Guest,
                (Guest.tenant_id == Booking.tenant_id) & (Guest.id == Booking.guest_id),
            )
            .join(
                BookingRoom,
                (BookingRoom.tenant_id == Booking.tenant_id)
                & (BookingRoom.booking_id == Booking.id),
            )
            .join(
                RoomAllocation,
                (RoomAllocation.tenant_id == BookingRoom.tenant_id)
                & (RoomAllocation.booking_room_id == BookingRoom.id),
            )
            .join(
                Room,
                (Room.tenant_id == RoomAllocation.tenant_id) & (Room.id == RoomAllocation.room_id),
            )
            .join(
                RoomType,
                (RoomType.tenant_id == BookingRoom.tenant_id)
                & (RoomType.property_id == BookingRoom.property_id)
                & (RoomType.id == BookingRoom.room_type_id),
            )
            .where(
                Booking.tenant_id == self._tenant_id,
                Booking.property_id == property_id,
                or_(
                    and_(
                        Booking.status == "confirmed",
                        Booking.check_in == arrival_date,
                    ),
                    and_(
                        Booking.status == "checked_in",
                        Booking.check_in <= arrival_date,
                        Booking.check_out > arrival_date,
                    ),
                ),
            )
            .order_by(Booking.check_in, Booking.booking_code, BookingRoom.line_number)
        )
        return [
            {
                "booking_id": booking.id,
                "booking_code": booking.booking_code,
                "status": booking.status.upper(),
                "property_id": booking.property_id,
                "check_in": booking.check_in,
                "check_out": booking.check_out,
                "guest_id": guest.id,
                "guest_name": f"{guest.first_name} {guest.last_name}",
                "guest_email": guest.normalized_email,
                "guest_phone": guest.phone,
                "guest_preferred_locale": guest.preferred_locale,
                "adult_count": booking.adult_count,
                "child_count": booking.child_count,
                "special_requests": booking.special_requests,
                "room_id": room.id,
                "room_number": room.room_number,
                "room_type_name": room_type.name,
                "housekeeping_status": room.housekeeping_status,
                "operational_status": room.operational_status,
                "total_amount": booking.total_amount,
                "currency": booking.currency,
            }
            for booking, guest, _, room, room_type in rows
        ]

    async def list_rooms(self, property_id: UUID) -> list[dict[str, Any]] | None:
        if await self.get_property(property_id) is None:
            return None
        rooms = await self._session.scalars(
            select(Room)
            .where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == property_id,
            )
            .order_by(Room.room_number, Room.id)
        )
        return [
            {
                "id": room.id,
                "room_number": room.room_number,
                "floor_label": room.floor_label,
                "operational_status": room.operational_status,
                "housekeeping_status": room.housekeeping_status,
            }
            for room in rooms
        ]

    async def available_rooms(self, booking_id: UUID) -> list[dict[str, Any]] | None:
        booking = await self.get_booking(booking_id)
        if booking is None:
            return None
        booking_room = await self._session.scalar(
            select(BookingRoom)
            .where(
                BookingRoom.tenant_id == self._tenant_id,
                BookingRoom.booking_id == booking_id,
            )
            .order_by(BookingRoom.line_number)
            .limit(1)
        )
        if booking_room is None:
            return None
        current_allocation_id = await self._session.scalar(
            select(RoomAllocation.id).where(
                RoomAllocation.tenant_id == self._tenant_id,
                RoomAllocation.booking_room_id == booking_room.id,
            )
        )
        if current_allocation_id is None:
            return None
        conflicting_allocation = (
            select(RoomAllocation.id)
            .where(
                RoomAllocation.tenant_id == self._tenant_id,
                RoomAllocation.room_id == Room.id,
                RoomAllocation.id != current_allocation_id,
                RoomAllocation.status.in_(("held", "confirmed", "checked_in")),
                RoomAllocation.check_in < booking.check_out,
                RoomAllocation.check_out > booking.check_in,
            )
            .exists()
        )
        rows = await self._session.execute(
            select(Room, RoomType)
            .join(
                RoomType,
                (RoomType.tenant_id == Room.tenant_id)
                & (RoomType.property_id == Room.property_id)
                & (RoomType.id == Room.room_type_id),
            )
            .where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == booking_room.property_id,
                Room.room_type_id == booking_room.room_type_id,
                Room.operational_status == "active",
                Room.housekeeping_status == "ready",
                ~conflicting_allocation,
            )
            .order_by(Room.room_number, Room.id)
        )
        return [
            {
                "id": room.id,
                "room_number": room.room_number,
                "floor_label": room.floor_label,
                "room_type_name": room_type.name,
                "housekeeping_status": room.housekeeping_status,
            }
            for room, room_type in rows
        ]

    async def assign_room(self, booking_id: UUID, room_id: UUID) -> bool:
        booking = await self.get_booking(booking_id, lock=True)
        if booking is None:
            return False
        if booking.status != "confirmed":
            raise ValueError("Only confirmed bookings may be assigned a room.")
        pairs = await self.list_booking_rooms(booking_id, lock=True)
        if len(pairs) != 1:
            raise ValueError("Room assignment requires a booking with exactly one room.")
        booking_room, allocation, current_room, _ = pairs[0]
        room = await self._session.scalar(
            select(Room)
            .where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == booking.property_id,
                Room.room_type_id == booking_room.room_type_id,
                Room.id == room_id,
                Room.operational_status == "active",
                Room.housekeeping_status == "ready",
            )
            .with_for_update(skip_locked=True)
        )
        if room is None:
            raise ValueError("The selected room is not ready for assignment.")
        conflict = await self._session.scalar(
            select(
                exists().where(
                    RoomAllocation.tenant_id == self._tenant_id,
                    RoomAllocation.room_id == room.id,
                    RoomAllocation.id != allocation.id,
                    RoomAllocation.status.in_(("held", "confirmed", "checked_in")),
                    RoomAllocation.check_in < allocation.check_out,
                    RoomAllocation.check_out > allocation.check_in,
                )
            )
        )
        if conflict:
            raise ValueError("The selected room is already allocated for these dates.")
        if room.id != current_room.id:
            allocation.room_id = room.id
            self._audit(
                "frontdesk.room_assigned",
                "booking",
                booking.id,
                {
                    "booking_id": str(booking.id),
                    "old_room_id": str(current_room.id),
                    "new_room_id": str(room.id),
                },
            )
            await self._session.flush()
        return True

    async def add_checkin_record(
        self,
        booking: Booking,
        rooms: list[tuple[BookingRoom, RoomAllocation, Room, RoomType]],
        notes: str | None,
    ) -> None:
        now = datetime.now(UTC)
        for booking_room, _, _, _ in rooms:
            self._session.add(
                CheckinRecord(
                    tenant_id=self._tenant_id,
                    booking_room_id=booking_room.id,
                    checked_in_at=now,
                    guest_id=booking.guest_id,
                    actor_user_id=self._user_id,
                    notes=notes,
                )
            )
        self._audit(
            "frontdesk.guest_checked_in",
            "booking",
            booking.id,
            {"from_status": "confirmed", "to_status": "checked_in"},
        )
        await self._session.flush()

    async def checkout_and_create_tasks(
        self,
        booking: Booking,
        rooms: list[tuple[BookingRoom, RoomAllocation, Room, RoomType]],
        notes: str | None,
    ) -> list[HousekeepingTask]:
        now = datetime.now(UTC)
        tasks = []
        room_ids = []
        for booking_room, _, room, _ in rooms:
            self._session.add(
                CheckoutRecord(
                    tenant_id=self._tenant_id,
                    booking_room_id=booking_room.id,
                    checked_out_at=now,
                    actor_user_id=self._user_id,
                    notes=notes,
                )
            )
            room.housekeeping_status = "dirty"
            task = HousekeepingTask(
                tenant_id=self._tenant_id,
                property_id=booking.property_id,
                room_id=room.id,
                booking_id=booking.id,
                status="open",
                priority="normal",
                instructions="Turnover cleaning after guest checkout.",
                created_by_user_id=self._user_id,
                updated_by_user_id=self._user_id,
            )
            self._session.add(task)
            tasks.append(task)
            room_ids.append(str(room.id))
        self._audit(
            "frontdesk.guest_checked_out",
            "booking",
            booking.id,
            {
                "from_status": "checked_in",
                "to_status": "checked_out",
                "room_ids": room_ids,
                "housekeeping_required": True,
            },
        )
        await self._session.flush()
        return tasks

    async def list_guest_charges(self, booking_id: UUID) -> list[GuestCharge] | None:
        booking = await self.get_booking(booking_id)
        if booking is None:
            return None
        rows = await self._session.scalars(
            select(GuestCharge)
            .where(
                GuestCharge.tenant_id == self._tenant_id,
                GuestCharge.booking_id == booking_id,
            )
            .order_by(GuestCharge.occurred_at, GuestCharge.id)
        )
        return list(rows)

    async def get_charge_by_idempotency_key(self, key: str) -> GuestCharge | None:
        return await self._session.scalar(
            select(GuestCharge).where(
                GuestCharge.tenant_id == self._tenant_id,
                GuestCharge.idempotency_key == key,
            )
        )

    async def create_guest_charge(
        self,
        booking: Booking,
        *,
        charge_code: str,
        description: str,
        quantity: Decimal,
        unit_amount: Decimal,
        tax_amount: Decimal,
        tax_rate: Decimal,
        idempotency_key: str,
        fingerprint: str,
    ) -> GuestCharge:
        charge = GuestCharge(
            tenant_id=self._tenant_id,
            property_id=booking.property_id,
            guest_id=booking.guest_id,
            booking_id=booking.id,
            charge_code=charge_code,
            description=description,
            quantity=quantity,
            unit_amount=unit_amount,
            tax_amount=tax_amount,
            tax_rate_snapshot=tax_rate,
            currency=booking.currency,
            occurred_at=datetime.now(UTC),
            status="posted",
            idempotency_key=idempotency_key,
            idempotency_fingerprint=fingerprint,
            created_by_user_id=self._user_id,
        )
        self._session.add(charge)
        self._audit(
            "frontdesk.guest_charge_posted",
            "guest_charge",
            charge.id,
            {
                "booking_id": str(booking.id),
                "charge_code": charge_code,
                "quantity": str(quantity),
                "unit_amount": str(unit_amount),
                "tax_amount": str(tax_amount),
            },
        )
        await self._session.flush()
        subtotal = (quantity * unit_amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        await post_ledger_entry(
            self._session,
            self._context,
            property_id=booking.property_id,
            guest_id=booking.guest_id,
            booking_id=booking.id,
            guest_charge_id=charge.id,
            entry_type="service_charge",
            side="debit",
            amount=subtotal,
            currency=charge.currency,
            description=description,
        )
        if tax_amount > 0:
            await post_ledger_entry(
                self._session,
                self._context,
                property_id=booking.property_id,
                guest_id=booking.guest_id,
                booking_id=booking.id,
                guest_charge_id=charge.id,
                entry_type="tax",
                side="debit",
                amount=tax_amount,
                currency=charge.currency,
                tax_rate_snapshot=tax_rate,
                description=f"Tax on {description}",
            )
        return charge

    async def list_assignees(self, permission_code: str) -> list[dict[str, Any]]:
        tenant_owner = (
            select(1)
            .select_from(UserRole)
            .join(
                Role,
                (Role.tenant_id == UserRole.tenant_id) & (Role.id == UserRole.role_id),
            )
            .where(
                UserRole.tenant_id == self._tenant_id,
                UserRole.user_id == User.id,
                Role.code == "tenant_owner",
            )
            .correlate(User)
            .exists()
        )
        rows = await self._session.execute(
            select(User.id, User.display_name)
            .join(
                UserMembership,
                (UserMembership.tenant_id == self._tenant_id)
                & (UserMembership.user_id == User.id),
            )
            .join(
                UserRole,
                (UserRole.tenant_id == UserMembership.tenant_id)
                & (UserRole.user_id == UserMembership.user_id),
            )
            .join(
                RolePermission,
                (RolePermission.tenant_id == UserRole.tenant_id)
                & (RolePermission.role_id == UserRole.role_id),
            )
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(
                UserMembership.tenant_id == self._tenant_id,
                UserMembership.status == "active",
                User.status == "active",
                Permission.code == permission_code,
                ~tenant_owner,
            )
            .distinct()
            .order_by(User.display_name, User.id)
        )
        return [{"user_id": user_id, "display_name": name} for user_id, name in rows]

    async def _assignee_has_permission(self, user_id: UUID, permission_code: str) -> bool:
        tenant_owner = (
            select(1)
            .select_from(UserRole)
            .join(
                Role,
                (Role.tenant_id == UserRole.tenant_id) & (Role.id == UserRole.role_id),
            )
            .where(
                UserRole.tenant_id == self._tenant_id,
                UserRole.user_id == UserMembership.user_id,
                Role.code == "tenant_owner",
            )
            .correlate(UserMembership)
            .exists()
        )
        eligible_assignee = (
            select(1)
            .select_from(UserMembership)
            .join(
                UserRole,
                (UserRole.tenant_id == UserMembership.tenant_id)
                & (UserRole.user_id == UserMembership.user_id),
            )
            .join(
                RolePermission,
                (RolePermission.tenant_id == UserRole.tenant_id)
                & (RolePermission.role_id == UserRole.role_id),
            )
            .join(Permission, Permission.id == RolePermission.permission_id)
            .join(User, User.id == UserMembership.user_id)
            .join(
                Role,
                (Role.tenant_id == UserRole.tenant_id)
                & (Role.id == UserRole.role_id),
            )
            .where(
                UserMembership.tenant_id == self._tenant_id,
                UserMembership.user_id == user_id,
                UserMembership.status == "active",
                User.status == "active",
                Permission.code == permission_code,
                ~tenant_owner,
            )
        )
        return bool(await self._session.scalar(select(eligible_assignee.exists())))

    async def list_assigned_tasks(self, user_id: UUID) -> list[dict[str, Any]]:
        housekeeping_rows = await self._session.execute(
            select(HousekeepingTask, Room.room_number, Property.name)
            .join(
                Room,
                (Room.tenant_id == HousekeepingTask.tenant_id)
                & (Room.property_id == HousekeepingTask.property_id)
                & (Room.id == HousekeepingTask.room_id),
            )
            .join(
                Property,
                (Property.tenant_id == HousekeepingTask.tenant_id)
                & (Property.id == HousekeepingTask.property_id),
            )
            .where(
                HousekeepingTask.tenant_id == self._tenant_id,
                HousekeepingTask.assigned_to_user_id == user_id,
                HousekeepingTask.status.in_(("assigned", "in_progress")),
            )
        )
        maintenance_rows = await self._session.execute(
            select(MaintenanceWorkOrder, Room.room_number, Property.name)
            .join(
                Room,
                (Room.tenant_id == MaintenanceWorkOrder.tenant_id)
                & (Room.property_id == MaintenanceWorkOrder.property_id)
                & (Room.id == MaintenanceWorkOrder.room_id),
            )
            .join(
                Property,
                (Property.tenant_id == MaintenanceWorkOrder.tenant_id)
                & (Property.id == MaintenanceWorkOrder.property_id),
            )
            .where(
                MaintenanceWorkOrder.tenant_id == self._tenant_id,
                MaintenanceWorkOrder.assigned_to_user_id == user_id,
                MaintenanceWorkOrder.status.in_(("assigned", "in_progress", "on_hold")),
            )
        )
        tasks = [
            {
                "task_type": "housekeeping",
                "id": task.id,
                "property_id": task.property_id,
                "property_name": property_name,
                "room_number": room_number,
                "title": "Housekeeping",
                "description": None,
                "instructions": task.instructions,
                "status": task.status,
                "priority": task.priority,
                "created_at": task.created_at,
                "completed_at": task.completed_at,
            }
            for task, room_number, property_name in housekeeping_rows
        ]
        tasks.extend(
            {
                "task_type": "maintenance",
                "id": order.id,
                "property_id": order.property_id,
                "property_name": property_name,
                "room_number": room_number,
                "title": order.title,
                "description": order.description,
                "instructions": None,
                "status": order.status,
                "priority": order.priority,
                "created_at": order.created_at,
                "completed_at": order.completed_at,
            }
            for order, room_number, property_name in maintenance_rows
        )
        return sorted(tasks, key=lambda task: (task["created_at"], str(task["id"])), reverse=True)

    async def list_housekeeping(
        self, property_id: UUID, status: str | None = None
    ) -> list[dict[str, Any]] | None:
        if await self.get_property(property_id) is None:
            return None
        statement = (
            select(HousekeepingTask, Room, User.display_name)
            .join(
                Room,
                (Room.tenant_id == HousekeepingTask.tenant_id)
                & (Room.property_id == HousekeepingTask.property_id)
                & (Room.id == HousekeepingTask.room_id),
            )
            .outerjoin(
                User,
                (User.id == HousekeepingTask.assigned_to_user_id),
            )
            .where(
                HousekeepingTask.tenant_id == self._tenant_id,
                HousekeepingTask.property_id == property_id,
            )
            .order_by(HousekeepingTask.created_at.desc(), HousekeepingTask.id)
        )
        if status:
            statement = statement.where(HousekeepingTask.status == status)
        rows = await self._session.execute(statement)
        return [
            {
                "id": task.id,
                "property_id": task.property_id,
                "room_id": room.id,
                "room_number": room.room_number,
                "booking_id": task.booking_id,
                "status": task.status,
                "priority": task.priority,
                "instructions": task.instructions,
                "assigned_to_user_id": task.assigned_to_user_id,
                "assigned_to_name": assigned_name,
                "created_at": task.created_at,
                "completed_at": task.completed_at,
            }
            for task, room, assigned_name in rows
        ]

    async def create_housekeeping_task(
        self,
        *,
        property_id: UUID,
        room_id: UUID,
        priority: str,
        instructions: str | None,
    ) -> HousekeepingTask | None:
        room = await self._session.scalar(
            select(Room)
            .where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == property_id,
                Room.id == room_id,
            )
            .with_for_update()
        )
        if room is None:
            return None
        occupied = await self._session.scalar(
            select(
                exists().where(
                    RoomAllocation.tenant_id == self._tenant_id,
                    RoomAllocation.room_id == room_id,
                    RoomAllocation.status == "checked_in",
                )
            )
        )
        if occupied:
            raise ValueError("Housekeeping cannot start while a guest occupies the room.")
        task = HousekeepingTask(
            tenant_id=self._tenant_id,
            property_id=property_id,
            room_id=room_id,
            status="open",
            priority=priority,
            instructions=instructions,
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        room.housekeeping_status = "dirty"
        self._session.add(task)
        self._audit(
            "housekeeping.task_created",
            "housekeeping_task",
            task.id,
            {"room_id": str(room_id), "status": "open"},
        )
        await self._session.flush()
        return task

    async def get_housekeeping_task(
        self, task_id: UUID, *, lock: bool = False
    ) -> HousekeepingTask | None:
        statement = select(HousekeepingTask).where(
            HousekeepingTask.tenant_id == self._tenant_id,
            HousekeepingTask.id == task_id,
        )
        if lock:
            statement = statement.with_for_update()
        return await self._session.scalar(statement)

    async def assign_housekeeping(self, task_id: UUID, user_id: UUID) -> HousekeepingTask | None:
        task = await self.get_housekeeping_task(task_id, lock=True)
        if task is None:
            return None
        if task.status not in {"open", "assigned"}:
            raise ValueError("Only open housekeeping tasks can be assigned.")
        if not await self._assignee_has_permission(user_id, "housekeeping.task.update"):
            raise PermissionError("The assignee is not an active housekeeping team member.")
        previous = task.assigned_to_user_id
        task.assigned_to_user_id = user_id
        task.status = "assigned"
        task.updated_by_user_id = self._user_id
        self._audit(
            "housekeeping.task_assigned",
            "housekeeping_task",
            task.id,
            {
                "old_assignee_id": str(previous) if previous else None,
                "new_assignee_id": str(user_id),
            },
        )
        await self._session.flush()
        return task

    async def transition_housekeeping(
        self,
        task_id: UUID,
        status: str,
        reason: str | None,
        *,
        assigned_user_id: UUID | None = None,
    ) -> HousekeepingTask | None:
        task = await self.get_housekeeping_task(task_id, lock=True)
        if task is None:
            return None
        if assigned_user_id is not None and task.assigned_to_user_id != assigned_user_id:
            return None
        allowed = {
            "open": {"cancelled"},
            "assigned": {"in_progress", "cancelled"},
            "in_progress": {"completed", "cancelled"},
        }
        if status not in allowed.get(task.status, set()):
            raise ValueError("The housekeeping task cannot transition to that status.")
        old_status = task.status
        now = datetime.now(UTC)
        task.status = status
        task.updated_by_user_id = self._user_id
        if status == "in_progress":
            task.started_at = now
        if status == "completed":
            task.completed_at = now
        room = await self._session.scalar(
            select(Room)
            .where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == task.property_id,
                Room.id == task.room_id,
            )
            .with_for_update()
        )
        if room is not None:
            if status == "in_progress":
                room.housekeeping_status = "cleaning"
            elif status == "cancelled":
                room.housekeeping_status = "dirty"
            elif status == "completed":
                other_active_task = await self._session.scalar(
                    select(
                        exists().where(
                            HousekeepingTask.tenant_id == self._tenant_id,
                            HousekeepingTask.room_id == task.room_id,
                            HousekeepingTask.id != task.id,
                            HousekeepingTask.status.in_(("open", "assigned", "in_progress")),
                        )
                    )
                )
                room.housekeeping_status = "dirty" if other_active_task else "ready"
        self._audit(
            "housekeeping.task_status_changed",
            "housekeeping_task",
            task.id,
            {
                "from_status": old_status,
                "to_status": status,
                "room_readiness": room.housekeeping_status if room else None,
                "reason": reason,
            },
        )
        await self._session.flush()
        return task

    async def list_maintenance(
        self, property_id: UUID, status: str | None = None
    ) -> list[dict[str, Any]] | None:
        if await self.get_property(property_id) is None:
            return None
        statement = (
            select(MaintenanceWorkOrder, Room, User.display_name)
            .join(
                Room,
                (Room.tenant_id == MaintenanceWorkOrder.tenant_id)
                & (Room.property_id == MaintenanceWorkOrder.property_id)
                & (Room.id == MaintenanceWorkOrder.room_id),
            )
            .outerjoin(
                User,
                User.id == MaintenanceWorkOrder.assigned_to_user_id,
            )
            .where(
                MaintenanceWorkOrder.tenant_id == self._tenant_id,
                MaintenanceWorkOrder.property_id == property_id,
            )
            .order_by(MaintenanceWorkOrder.created_at.desc(), MaintenanceWorkOrder.id)
        )
        if status:
            statement = statement.where(MaintenanceWorkOrder.status == status)
        rows = await self._session.execute(statement)
        return [
            {
                "id": order.id,
                "property_id": order.property_id,
                "room_id": room.id,
                "room_number": room.room_number,
                "title": order.title,
                "description": order.description,
                "status": order.status,
                "priority": order.priority,
                "assigned_to_user_id": order.assigned_to_user_id,
                "assigned_to_name": assigned_name,
                "created_at": order.created_at,
                "completed_at": order.completed_at,
            }
            for order, room, assigned_name in rows
        ]

    async def create_maintenance_work_order(
        self,
        *,
        property_id: UUID,
        room_id: UUID,
        title: str,
        description: str,
        priority: str,
    ) -> MaintenanceWorkOrder | None:
        room = await self._session.scalar(
            select(Room)
            .where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == property_id,
                Room.id == room_id,
            )
            .with_for_update()
        )
        if room is None or room.operational_status == "retired":
            return None
        occupied = await self._session.scalar(
            select(
                exists().where(
                    RoomAllocation.tenant_id == self._tenant_id,
                    RoomAllocation.room_id == room_id,
                    RoomAllocation.status == "checked_in",
                )
            )
        )
        if occupied:
            raise ValueError("Maintenance cannot take a room out of service during an active stay.")
        order = MaintenanceWorkOrder(
            tenant_id=self._tenant_id,
            property_id=property_id,
            room_id=room_id,
            title=title,
            description=description,
            priority=priority,
            status="open",
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
            took_room_out_of_service=room.operational_status == "active",
        )
        if room.operational_status == "active":
            room.operational_status = "maintenance"
        self._session.add(order)
        self._audit(
            "maintenance.work_order_created",
            "maintenance_work_order",
            order.id,
            {"room_id": str(room_id), "status": "open"},
        )
        await self._session.flush()
        return order

    async def get_maintenance_work_order(
        self, order_id: UUID, *, lock: bool = False
    ) -> MaintenanceWorkOrder | None:
        statement = select(MaintenanceWorkOrder).where(
            MaintenanceWorkOrder.tenant_id == self._tenant_id,
            MaintenanceWorkOrder.id == order_id,
        )
        if lock:
            statement = statement.with_for_update()
        return await self._session.scalar(statement)

    async def assign_maintenance(
        self, order_id: UUID, user_id: UUID
    ) -> MaintenanceWorkOrder | None:
        order = await self.get_maintenance_work_order(order_id, lock=True)
        if order is None:
            return None
        if order.status not in {"open", "assigned"}:
            raise ValueError("Only open maintenance work orders can be assigned.")
        if not await self._assignee_has_permission(user_id, "maintenance.task.update"):
            raise PermissionError("The assignee is not an active maintenance team member.")
        previous = order.assigned_to_user_id
        order.assigned_to_user_id = user_id
        order.status = "assigned"
        order.updated_by_user_id = self._user_id
        self._audit(
            "maintenance.work_order_assigned",
            "maintenance_work_order",
            order.id,
            {
                "old_assignee_id": str(previous) if previous else None,
                "new_assignee_id": str(user_id),
            },
        )
        await self._session.flush()
        return order

    async def transition_maintenance(
        self,
        order_id: UUID,
        status: str,
        reason: str | None,
        *,
        assigned_user_id: UUID | None = None,
    ) -> MaintenanceWorkOrder | None:
        order = await self.get_maintenance_work_order(order_id, lock=True)
        if order is None:
            return None
        if assigned_user_id is not None and order.assigned_to_user_id != assigned_user_id:
            return None
        allowed = {
            "open": {"in_progress", "cancelled"},
            "assigned": {"in_progress", "cancelled"},
            "in_progress": {"on_hold", "completed", "cancelled"},
            "on_hold": {"in_progress", "cancelled"},
        }
        if status not in allowed.get(order.status, set()):
            raise ValueError("The maintenance work order cannot transition to that status.")
        old_status = order.status
        order.status = status
        order.updated_by_user_id = self._user_id
        if status == "completed":
            order.completed_at = datetime.now(UTC)
        room = await self._session.scalar(
            select(Room)
            .where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == order.property_id,
                Room.id == order.room_id,
            )
            .with_for_update()
        )
        if room is not None and status in {"completed", "cancelled"}:
            another_active = await self._session.scalar(
                select(
                    exists().where(
                        MaintenanceWorkOrder.tenant_id == self._tenant_id,
                        MaintenanceWorkOrder.room_id == room.id,
                        MaintenanceWorkOrder.id != order.id,
                        MaintenanceWorkOrder.status.in_(
                            ("open", "assigned", "in_progress", "on_hold")
                        ),
                    )
                )
            )
            room_was_taken_out_of_service = await self._session.scalar(
                select(
                    exists().where(
                        MaintenanceWorkOrder.tenant_id == self._tenant_id,
                        MaintenanceWorkOrder.room_id == room.id,
                        MaintenanceWorkOrder.took_room_out_of_service.is_(True),
                    )
                )
            )
            if (
                not another_active
                and room_was_taken_out_of_service
                and room.operational_status == "maintenance"
            ):
                room.operational_status = "active"
        self._audit(
            "maintenance.work_order_status_changed",
            "maintenance_work_order",
            order.id,
            {
                "from_status": old_status,
                "to_status": status,
                "reason": reason,
                "room_operational_status": room.operational_status if room else None,
            },
        )
        await self._session.flush()
        return order
