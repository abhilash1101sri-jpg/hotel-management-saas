from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import case, func, select, text

from hotel_management.db.models import (
    Booking,
    BookingIdempotencyKey,
    BookingPromotion,
    BookingRoom,
    BookingStatusHistory,
    Guest,
    GuestLedgerEntry,
    Payment,
    Property,
    Refund,
    Room,
    RoomAllocation,
    RoomRateCalendar,
    RoomRatePlan,
    RoomType,
)
from hotel_management.db.tenant import TenantDatabase


class NoAvailableRoom(Exception):
    pass


class BookingRepository:
    def __init__(self, database: TenantDatabase) -> None:
        self._database = database
        self._session = database.session
        self._tenant_id = database.context.tenant_id
        self._user_id = database.context.user_id if database.context.user_id.int != 0 else None

    async def lock_idempotency_key(self, operation: str, key: str) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
            {"scope": f"{self._tenant_id}:{operation}:{key}"},
        )

    async def get_idempotency(self, operation: str, key: str) -> BookingIdempotencyKey | None:
        return await self._session.scalar(
            select(BookingIdempotencyKey).where(
                BookingIdempotencyKey.tenant_id == self._tenant_id,
                BookingIdempotencyKey.operation == operation,
                BookingIdempotencyKey.idempotency_key == key,
            )
        )

    async def add_idempotency(
        self,
        *,
        operation: str,
        key: str,
        fingerprint: str,
        booking_id: UUID | None,
    ) -> BookingIdempotencyKey:
        record = BookingIdempotencyKey(
            tenant_id=self._tenant_id,
            operation=operation,
            idempotency_key=key,
            request_fingerprint=fingerprint,
            booking_id=booking_id,
        )
        self._session.add(record)
        await self._session.flush()
        return record

    async def set_idempotency_booking(
        self, record: BookingIdempotencyKey, booking_id: UUID
    ) -> None:
        record.booking_id = booking_id
        await self._session.flush()

    async def get_property(self, property_id: UUID, *, lock: bool = False) -> Property | None:
        statement = select(Property).where(
            Property.tenant_id == self._tenant_id,
            Property.id == property_id,
            Property.status == "active",
        )
        if lock:
            statement = statement.with_for_update()
        return await self._session.scalar(statement)

    async def update_property_tax_rate(
        self, property_id: UUID, tax_rate: Decimal
    ) -> Property | None:
        property_record = await self.get_property(property_id, lock=True)
        if property_record is None:
            return None
        property_record.tax_rate = tax_rate
        property_record.updated_by_user_id = self._user_id
        await self._session.flush()
        return property_record

    async def list_public_properties(self) -> list[dict[str, Any]]:
        result = await self._session.execute(
            select(Property.id, Property.name, Property.currency)
            .where(
                Property.tenant_id == self._tenant_id,
                Property.status == "active",
            )
            .order_by(Property.name)
        )
        return [
            {"property_id": property_id, "property_name": name, "currency": currency}
            for property_id, name, currency in result
        ]

    async def get_room_type(
        self, property_id: UUID, room_type_id: UUID, *, lock: bool = False
    ) -> RoomType | None:
        statement = select(RoomType).where(
            RoomType.tenant_id == self._tenant_id,
            RoomType.property_id == property_id,
            RoomType.id == room_type_id,
            RoomType.status == "active",
        )
        if lock:
            statement = statement.with_for_update()
        return await self._session.scalar(statement)

    async def get_rate_plan(self, room_type_id: UUID, rate_plan_id: UUID) -> RoomRatePlan | None:
        return await self._session.scalar(
            select(RoomRatePlan).where(
                RoomRatePlan.tenant_id == self._tenant_id,
                RoomRatePlan.room_type_id == room_type_id,
                RoomRatePlan.id == rate_plan_id,
                RoomRatePlan.status == "active",
            )
        )

    async def get_calendar(
        self, rate_plan_id: UUID, check_in: date, check_out: date
    ) -> list[RoomRateCalendar]:
        result = await self._session.scalars(
            select(RoomRateCalendar)
            .where(
                RoomRateCalendar.tenant_id == self._tenant_id,
                RoomRateCalendar.room_rate_plan_id == rate_plan_id,
                RoomRateCalendar.stay_date >= check_in,
                RoomRateCalendar.stay_date < check_out,
            )
            .order_by(RoomRateCalendar.stay_date)
        )
        return list(result)

    async def get_promotion(self, property_id: UUID, code: str | None) -> BookingPromotion | None:
        if not code:
            return None
        return await self._session.scalar(
            select(BookingPromotion).where(
                BookingPromotion.tenant_id == self._tenant_id,
                BookingPromotion.property_id == property_id,
                BookingPromotion.code == code,
                BookingPromotion.status == "active",
            )
        )

    async def list_promotions(self, property_id: UUID, limit: int = 100) -> list[BookingPromotion]:
        result = await self._session.scalars(
            select(BookingPromotion)
            .where(
                BookingPromotion.tenant_id == self._tenant_id,
                BookingPromotion.property_id == property_id,
            )
            .order_by(BookingPromotion.code)
            .limit(limit)
        )
        return list(result)

    async def create_promotion(self, values: dict[str, Any]) -> BookingPromotion | None:
        if await self.get_property(values["property_id"]) is None:
            return None
        promotion = BookingPromotion(
            **values,
            tenant_id=self._tenant_id,
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        self._session.add(promotion)
        await self._session.flush()
        return promotion

    async def update_promotion(
        self, property_id: UUID, promotion_id: UUID, status: str
    ) -> BookingPromotion | None:
        promotion = await self._session.scalar(
            select(BookingPromotion).where(
                BookingPromotion.tenant_id == self._tenant_id,
                BookingPromotion.property_id == property_id,
                BookingPromotion.id == promotion_id,
            )
        )
        if promotion is None:
            return None
        promotion.status = status
        promotion.updated_by_user_id = self._user_id
        await self._session.flush()
        return promotion

    async def expire_holds(self, property_id: UUID | None = None) -> int:
        expired_bookings = await self._session.scalars(
            select(Booking)
            .where(
                Booking.tenant_id == self._tenant_id,
                Booking.status.in_(("held", "pending")),
                *((Booking.property_id == property_id,) if property_id is not None else ()),
                Booking.id.in_(
                    select(BookingRoom.booking_id)
                    .join(
                        RoomAllocation,
                        (RoomAllocation.tenant_id == BookingRoom.tenant_id)
                        & (RoomAllocation.booking_room_id == BookingRoom.id),
                    )
                    .where(
                        BookingRoom.tenant_id == self._tenant_id,
                        RoomAllocation.status == "held",
                        RoomAllocation.hold_expires_at <= func.clock_timestamp(),
                        BookingRoom.booking_id == Booking.id,
                    )
                ),
            )
            .order_by(Booking.id)
            .with_for_update(skip_locked=True)
        )
        bookings = list(expired_bookings)
        for booking in bookings:
            allocations = await self._session.scalars(
                select(RoomAllocation)
                .join(
                    BookingRoom,
                    (BookingRoom.tenant_id == RoomAllocation.tenant_id)
                    & (BookingRoom.id == RoomAllocation.booking_room_id),
                )
                .where(
                    BookingRoom.booking_id == booking.id,
                    RoomAllocation.tenant_id == self._tenant_id,
                    RoomAllocation.status == "held",
                )
                .with_for_update()
            )
            now = datetime.now(UTC)
            for allocation in allocations:
                allocation.status = "expired"
                allocation.released_at = now
            latest = await self._session.scalar(
                select(func.max(BookingStatusHistory.sequence_no)).where(
                    BookingStatusHistory.tenant_id == self._tenant_id,
                    BookingStatusHistory.booking_id == booking.id,
                )
            )
            self._session.add(
                BookingStatusHistory(
                    tenant_id=self._tenant_id,
                    booking_id=booking.id,
                    sequence_no=(latest or 0) + 1,
                    from_status=booking.status,
                    to_status="expired",
                    actor_user_id=self._user_id,
                    reason="Temporary inventory hold expired.",
                )
            )
            booking.status = "expired"
            booking.updated_by_user_id = self._user_id
        await self._session.flush()
        return len(bookings)

    async def available_room_count(
        self,
        property_id: UUID,
        room_type_id: UUID,
        check_in: date,
        check_out: date,
    ) -> int:
        overlapping_allocation = (
            select(RoomAllocation.id)
            .where(
                RoomAllocation.tenant_id == self._tenant_id,
                RoomAllocation.room_id == Room.id,
                RoomAllocation.status.in_(("held", "confirmed", "checked_in")),
                RoomAllocation.check_in < check_out,
                RoomAllocation.check_out > check_in,
            )
            .exists()
        )
        return int(
            await self._session.scalar(
                select(func.count(Room.id)).where(
                    Room.tenant_id == self._tenant_id,
                    Room.property_id == property_id,
                    Room.room_type_id == room_type_id,
                    Room.operational_status == "active",
                    Room.housekeeping_status == "ready",
                    ~overlapping_allocation,
                )
            )
            or 0
        )

    async def list_public_options(self, property_id: UUID) -> list[dict[str, Any]]:
        rows = await self._session.execute(
            select(
                Property.id,
                Property.name,
                Property.currency,
                RoomType.id,
                RoomType.name,
                RoomType.max_occupancy,
                RoomRatePlan.id,
                RoomRatePlan.name,
            )
            .join(
                RoomType,
                (RoomType.tenant_id == Property.tenant_id) & (RoomType.property_id == Property.id),
            )
            .join(
                RoomRatePlan,
                (RoomRatePlan.tenant_id == RoomType.tenant_id)
                & (RoomRatePlan.room_type_id == RoomType.id),
            )
            .where(
                Property.tenant_id == self._tenant_id,
                Property.id == property_id,
                Property.status == "active",
                RoomType.status == "active",
                RoomRatePlan.status == "active",
            )
            .order_by(RoomType.name, RoomRatePlan.name)
        )
        return [
            {
                "property_id": property_id,
                "property_name": name,
                "currency": currency,
                "room_type_id": room_type_id,
                "room_type_name": room_type_name,
                "max_occupancy": max_occupancy,
                "rate_plan_id": rate_plan_id,
                "rate_plan_name": rate_plan_name,
            }
            for (
                _,
                name,
                currency,
                room_type_id,
                room_type_name,
                max_occupancy,
                rate_plan_id,
                rate_plan_name,
            ) in rows
        ]

    async def flush(self) -> None:
        await self._session.flush()

    async def find_or_create_guest(
        self,
        *,
        first_name: str,
        last_name: str,
        email: str | None,
        phone: str | None,
        update_existing: bool,
    ) -> Guest:
        guest = None
        if email:
            guest = await self._session.scalar(
                select(Guest)
                .where(
                    Guest.tenant_id == self._tenant_id,
                    Guest.normalized_email == email,
                )
                .order_by(Guest.id)
                .limit(1)
            )
        if guest is None:
            guest = Guest(
                tenant_id=self._tenant_id,
                first_name=first_name,
                last_name=last_name,
                normalized_email=email,
                phone=phone,
                created_by_user_id=self._user_id,
                updated_by_user_id=self._user_id,
            )
            self._session.add(guest)
            await self._session.flush()
        elif update_existing:
            guest.first_name = first_name
            guest.last_name = last_name
            guest.phone = phone
            guest.updated_by_user_id = self._user_id
        return guest

    async def create_guest(
        self, *, first_name: str, last_name: str, email: str | None, phone: str | None
    ) -> Guest:
        guest = Guest(
            tenant_id=self._tenant_id,
            first_name=first_name,
            last_name=last_name,
            normalized_email=email,
            phone=phone,
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        self._session.add(guest)
        await self._session.flush()
        return guest

    async def create_booking_records(
        self,
        *,
        property: Property,
        room_type: RoomType,
        guest: Guest,
        check_in: date,
        check_out: date,
        adults: int,
        children: int,
        status: str,
        source: str,
        amount: Decimal,
        subtotal: Decimal,
        tax: Decimal,
        discount: Decimal,
        currency: str,
        rate_snapshot: dict[str, Any],
        promotion_code: str | None,
        hold_expires_at: datetime | None,
        confirmation_token_hash: str | None,
        special_requests: str | None,
        payment_method: str | None,
    ) -> Booking:
        booking = Booking(
            tenant_id=self._tenant_id,
            property_id=property.id,
            guest_id=guest.id,
            booking_code=f"HB-{uuid4().hex[:16].upper()}",
            status=status,
            check_in=check_in,
            check_out=check_out,
            total_amount=amount,
            currency=currency,
            adult_count=adults,
            child_count=children,
            source=source,
            payment_method=payment_method,
            special_requests=special_requests,
            public_confirmation_token_hash=confirmation_token_hash,
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        self._session.add(booking)
        await self._session.flush()
        booking_room = BookingRoom(
            tenant_id=self._tenant_id,
            booking_id=booking.id,
            property_id=property.id,
            room_type_id=room_type.id,
            line_number=1,
            adults=adults,
            children=children,
            currency=currency,
            room_amount=subtotal,
            tax_amount=tax,
            discount_amount=discount,
            rate_snapshot={
                **rate_snapshot,
                "promotion_code": promotion_code,
            },
            created_by_user_id=self._user_id,
            updated_by_user_id=self._user_id,
        )
        self._session.add(booking_room)
        await self._session.flush()
        room = await self._session.scalar(
            select(Room)
            .where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == property.id,
                Room.room_type_id == room_type.id,
                Room.operational_status == "active",
                Room.housekeeping_status == "ready",
                ~select(RoomAllocation.id)
                .where(
                    RoomAllocation.tenant_id == self._tenant_id,
                    RoomAllocation.room_id == Room.id,
                    RoomAllocation.status.in_(("held", "confirmed", "checked_in")),
                    RoomAllocation.check_in < check_out,
                    RoomAllocation.check_out > check_in,
                )
                .exists(),
            )
            .order_by(Room.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if room is None:
            raise NoAvailableRoom
        self._session.add(
            RoomAllocation(
                tenant_id=self._tenant_id,
                booking_room_id=booking_room.id,
                property_id=property.id,
                room_id=room.id,
                room_type_id=room_type.id,
                check_in=check_in,
                check_out=check_out,
                status="held" if status in ("held", "pending") else "confirmed",
                hold_expires_at=hold_expires_at if status in ("held", "pending") else None,
                created_by_user_id=self._user_id,
            )
        )
        self._session.add(
            BookingStatusHistory(
                tenant_id=self._tenant_id,
                booking_id=booking.id,
                sequence_no=1,
                from_status=None,
                to_status=status,
                actor_user_id=self._user_id,
                reason="Booking created.",
            )
        )
        await self._session.flush()
        return booking

    async def get_booking(self, booking_id: UUID, *, lock: bool = False) -> Booking | None:
        statement = select(Booking).where(
            Booking.tenant_id == self._tenant_id,
            Booking.id == booking_id,
        )
        if lock:
            statement = statement.with_for_update()
        return await self._session.scalar(statement)

    async def booking_response_data(self, booking: Booking) -> dict[str, Any] | None:
        row = await self._session.execute(
            select(Guest, BookingRoom, RoomAllocation)
            .join(
                BookingRoom,
                (BookingRoom.tenant_id == Guest.tenant_id)
                & (BookingRoom.booking_id == booking.id)
                & (BookingRoom.tenant_id == self._tenant_id),
            )
            .outerjoin(
                RoomAllocation,
                (RoomAllocation.tenant_id == BookingRoom.tenant_id)
                & (RoomAllocation.booking_room_id == BookingRoom.id),
            )
            .where(Guest.tenant_id == self._tenant_id, Guest.id == booking.guest_id)
            .limit(1)
        )
        record = row.first()
        if record is None:
            return None
        guest, booking_room, allocation = record
        return {
            "id": booking.id,
            "booking_code": booking.booking_code,
            "property_id": booking.property_id,
            "guest_id": guest.id,
            "guest_name": f"{guest.first_name} {guest.last_name}",
            "guest_email": guest.normalized_email,
            "status": booking.status.upper(),
            "source": booking.source,
            "payment_method": booking.payment_method,
            "check_in": booking.check_in,
            "check_out": booking.check_out,
            "adults": booking.adult_count,
            "children": booking.child_count,
            "currency": booking.currency,
            "room_amount": booking_room.room_amount,
            "tax_amount": booking_room.tax_amount,
            "discount_amount": booking_room.discount_amount,
            "total_amount": booking.total_amount,
            "promotion_code": booking_room.rate_snapshot.get("promotion_code"),
            "hold_expires_at": allocation.hold_expires_at if allocation else None,
            "created_at": booking.created_at,
        }

    async def list_bookings(self, property_id: UUID, *, limit: int = 100) -> list[Booking]:
        result = await self._session.scalars(
            select(Booking)
            .where(
                Booking.tenant_id == self._tenant_id,
                Booking.property_id == property_id,
            )
            .order_by(Booking.created_at.desc(), Booking.id)
            .limit(limit)
        )
        return list(result)

    async def add_status_history(
        self, booking: Booking, to_status: str, reason: str | None
    ) -> None:
        latest = await self._session.scalar(
            select(func.max(BookingStatusHistory.sequence_no)).where(
                BookingStatusHistory.tenant_id == self._tenant_id,
                BookingStatusHistory.booking_id == booking.id,
            )
        )
        previous_status = booking.status
        booking.status = to_status
        booking.updated_by_user_id = self._user_id
        self._session.add(
            BookingStatusHistory(
                tenant_id=self._tenant_id,
                booking_id=booking.id,
                sequence_no=(latest or 0) + 1,
                from_status=previous_status,
                to_status=to_status,
                actor_user_id=self._user_id,
                reason=reason,
            )
        )
        if to_status in (
            "confirmed",
            "checked_in",
            "cancelled",
            "expired",
            "no_show",
            "checked_out",
        ):
            allocations = await self._session.scalars(
                select(RoomAllocation)
                .join(
                    BookingRoom,
                    (BookingRoom.tenant_id == RoomAllocation.tenant_id)
                    & (BookingRoom.id == RoomAllocation.booking_room_id),
                )
                .where(
                    BookingRoom.booking_id == booking.id,
                    RoomAllocation.tenant_id == self._tenant_id,
                    RoomAllocation.status.in_(("held", "confirmed", "checked_in")),
                )
                .with_for_update()
            )
            for allocation in allocations:
                if to_status == "confirmed":
                    allocation.status = "confirmed"
                    allocation.hold_expires_at = None
                elif to_status == "checked_in":
                    allocation.status = "checked_in"
                    allocation.hold_expires_at = None
                elif to_status == "checked_out":
                    allocation.status = "released"
                    allocation.released_at = datetime.now(UTC)
                elif to_status in ("cancelled", "expired", "no_show"):
                    allocation.status = "released" if to_status != "expired" else "expired"
                    allocation.released_at = datetime.now(UTC)
        await self._session.flush()

    async def list_status_history(self, booking_id: UUID) -> list[BookingStatusHistory]:
        result = await self._session.scalars(
            select(BookingStatusHistory)
            .where(
                BookingStatusHistory.tenant_id == self._tenant_id,
                BookingStatusHistory.booking_id == booking_id,
            )
            .order_by(BookingStatusHistory.sequence_no)
        )
        return list(result)

    async def booking_payment_history(self, booking_id: UUID) -> list[dict[str, Any]]:
        payments = list(
            await self._session.scalars(
                select(Payment)
                .where(
                    Payment.tenant_id == self._tenant_id,
                    Payment.booking_id == booking_id,
                )
                .order_by(Payment.created_at, Payment.id)
            )
        )
        refunds = list(
            await self._session.scalars(
                select(Refund)
                .join(
                    Payment,
                    (Payment.tenant_id == Refund.tenant_id)
                    & (Payment.id == Refund.payment_id),
                )
                .where(
                    Refund.tenant_id == self._tenant_id,
                    Payment.tenant_id == self._tenant_id,
                    Payment.booking_id == booking_id,
                )
                .order_by(Refund.created_at, Refund.id)
            )
        )
        events = [
            {
                "id": payment.id,
                "event_type": "payment",
                "amount": payment.amount,
                "currency": payment.currency,
                "provider": payment.provider,
                "provider_reference": payment.provider_reference,
                "status": payment.status,
                "occurred_at": payment.paid_at or payment.created_at,
                "reason": None,
            }
            for payment in payments
        ]
        events.extend(
            {
                "id": refund.id,
                "event_type": "refund",
                "amount": refund.amount,
                "currency": refund.currency,
                "provider": refund.provider,
                "provider_reference": refund.provider_reference,
                "status": refund.status,
                "occurred_at": refund.refunded_at or refund.created_at,
                "reason": refund.reason,
            }
            for refund in refunds
        )
        return sorted(events, key=lambda event: (event["occurred_at"], str(event["id"])))

    async def list_guests(self, limit: int = 100) -> list[Guest]:
        result = await self._session.scalars(
            select(Guest)
            .where(Guest.tenant_id == self._tenant_id)
            .order_by(Guest.last_name, Guest.first_name)
            .limit(limit)
        )
        return list(result)

    async def get_available_options(
        self, property_id: UUID, check_in: date, check_out: date
    ) -> list[dict[str, Any]]:
        plans = await self._session.execute(
            select(RoomType, RoomRatePlan)
            .join(
                RoomRatePlan,
                (RoomRatePlan.tenant_id == RoomType.tenant_id)
                & (RoomRatePlan.room_type_id == RoomType.id),
            )
            .where(
                RoomType.tenant_id == self._tenant_id,
                RoomType.property_id == property_id,
                RoomType.status == "active",
                RoomRatePlan.status == "active",
            )
            .order_by(RoomType.name, RoomRatePlan.name)
        )
        output = []
        for room_type, plan in plans:
            count = await self.available_room_count(property_id, room_type.id, check_in, check_out)
            output.append(
                {
                    "rate_plan_id": plan.id,
                    "rate_plan_name": plan.name,
                    "room_type_id": room_type.id,
                    "room_type_name": room_type.name,
                    "available_rooms": count,
                    "currency": plan.currency,
                }
            )
        return output

    async def add_offline_payment(
        self,
        *,
        booking: Booking,
        amount: Decimal,
        reference: str | None,
        key: str,
        fingerprint: str,
    ) -> Payment:
        payment = Payment(
            tenant_id=self._tenant_id,
            property_id=booking.property_id,
            guest_id=booking.guest_id,
            booking_id=booking.id,
            provider="offline",
            provider_reference=reference,
            idempotency_key=key,
            idempotency_fingerprint=fingerprint,
            amount=amount,
            currency=booking.currency,
            status="succeeded",
            paid_at=datetime.now(UTC),
            created_by_user_id=self._user_id,
        )
        self._session.add(payment)
        await self._session.flush()
        return payment

    async def get_payment_by_key(self, key: str) -> Payment | None:
        return await self._session.scalar(
            select(Payment).where(
                Payment.tenant_id == self._tenant_id,
                Payment.idempotency_key == key,
            )
        )

    async def succeeded_payment_total(self, booking_id: UUID) -> Decimal:
        succeeded = await self._session.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.tenant_id == self._tenant_id,
                Payment.booking_id == booking_id,
                Payment.status == "succeeded",
            )
        )
        refunded = await self._session.scalar(
            select(func.coalesce(func.sum(Refund.amount), 0))
            .join(Payment, Payment.id == Refund.payment_id)
            .where(
                Refund.tenant_id == self._tenant_id,
                Payment.booking_id == booking_id,
                Refund.status == "succeeded",
            )
        )
        return (succeeded or Decimal("0")) - (refunded or Decimal("0"))

    async def booking_ledger_balance(self, booking_id: UUID) -> Decimal:
        balance = await self._session.scalar(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (GuestLedgerEntry.side == "debit", GuestLedgerEntry.amount),
                            else_=-GuestLedgerEntry.amount,
                        )
                    ),
                    Decimal("0.00"),
                )
            ).where(
                GuestLedgerEntry.tenant_id == self._tenant_id,
                GuestLedgerEntry.booking_id == booking_id,
            )
        )
        return balance or Decimal("0.00")
