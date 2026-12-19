import hashlib
import hmac
import json
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from hotel_management.api.booking_schemas import BookingRequest
from hotel_management.db.booking_repositories import BookingRepository, NoAvailableRoom
from hotel_management.db.financial_ledger import post_ledger_entry
from hotel_management.db.models import Booking, BookingPromotion, BookingStatusHistory, Payment
from hotel_management.db.tenant import TenantDatabase
from hotel_management.services.financial_posting import post_confirmed_booking_charges

_CENT = Decimal("0.01")
_ALLOWED_TRANSITIONS = {
    "held": {"pending", "confirmed", "cancelled", "expired"},
    "pending": {"confirmed", "cancelled", "expired"},
    "confirmed": {"checked_in", "cancelled", "no_show"},
    "checked_in": {"checked_out"},
}


class BookingNotFound(Exception):
    pass


class BookingUnavailable(Exception):
    pass


class InvalidBookingRate(Exception):
    pass


class InvalidPromotion(Exception):
    pass


class BookingIdempotencyConflict(Exception):
    pass


class InvalidBookingTransition(Exception):
    pass


class BookingHoldExpired(Exception):
    pass


class PaymentAmountInvalid(Exception):
    def __init__(self, outstanding_balance: Decimal, currency: str) -> None:
        self.outstanding_balance = outstanding_balance
        self.currency = currency
        super().__init__("Payment exceeds the outstanding booking balance.")


class BookingEngine:
    def __init__(
        self,
        database: TenantDatabase,
        *,
        confirmation_secret: str | None = None,
        hold_minutes: int = 15,
    ) -> None:
        self._database = database
        self._repository = BookingRepository(database)
        self._tenant_id = database.context.tenant_id
        self._confirmation_secret = confirmation_secret
        self._hold_minutes = hold_minutes

    @staticmethod
    def _money(value: Decimal) -> Decimal:
        return value.quantize(_CENT, rounding=ROUND_HALF_UP)

    @staticmethod
    def _fingerprint(value: dict[str, Any]) -> str:
        serialized = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(serialized.encode()).hexdigest()

    def _confirmation_token(self, booking_id: UUID, idempotency_key: str) -> str:
        if not self._confirmation_secret:
            raise RuntimeError("ACCESS_TOKEN_SECRET is required for public booking confirmation.")
        message = f"booking-confirm:{self._tenant_id}:{booking_id}:{idempotency_key}".encode()
        return hmac.new(
            self._confirmation_secret.encode(),
            message,
            hashlib.sha256,
        ).hexdigest()

    async def availability(
        self,
        *,
        property_id: UUID,
        check_in: date,
        check_out: date,
        adults: int,
        children: int,
        room_type_id: UUID | None = None,
        promotion_code: str | None = None,
    ) -> list[dict[str, Any]]:
        await self._repository.expire_holds(property_id)
        property_record = await self._repository.get_property(property_id)
        if property_record is None:
            raise BookingNotFound
        options = await self._repository.get_available_options(property_id, check_in, check_out)
        nights = (check_out - check_in).days
        matching = []
        for option in options:
            if room_type_id and option["room_type_id"] != room_type_id:
                continue
            room_type = await self._repository.get_room_type(property_id, option["room_type_id"])
            plan = await self._repository.get_rate_plan(
                option["room_type_id"], option["rate_plan_id"]
            )
            if (
                room_type is None
                or plan is None
                or adults + children > room_type.max_occupancy
                or option["available_rooms"] == 0
                or plan.currency != property_record.currency
            ):
                continue
            calendar = await self._repository.get_calendar(plan.id, check_in, check_out)
            if (
                len(calendar) != nights
                or any(item.is_closed for item in calendar)
                or any(item.currency != property_record.currency for item in calendar)
                or any(
                    item.minimum_stay is not None and nights < item.minimum_stay
                    for item in calendar
                )
            ):
                continue
            subtotal = self._money(sum((item.amount for item in calendar), Decimal("0")))
            discount = Decimal("0")
            if promotion_code:
                promotion = await self._repository.get_promotion(
                    property_record.id, promotion_code.strip().upper()
                )
                if promotion is None:
                    raise InvalidPromotion
                discount = self._calculate_discount(subtotal, promotion)
            taxable_subtotal = subtotal - discount
            tax = self._money(taxable_subtotal * property_record.tax_rate / Decimal("100"))
            option.update(
                {
                    "room_amount": subtotal,
                    "tax_amount": tax,
                    "discount_amount": discount,
                    "total_amount": taxable_subtotal + tax,
                }
            )
            matching.append(option)
        return matching

    def _calculate_discount(self, subtotal: Decimal, promotion: BookingPromotion) -> Decimal:
        if promotion.discount_type == "percentage":
            discount = self._money(subtotal * promotion.discount_value / Decimal("100"))
        else:
            discount = min(subtotal, promotion.discount_value)
        return min(subtotal, self._money(discount))

    async def create_booking(
        self,
        request: BookingRequest,
        *,
        source: str,
        public: bool,
        idempotency_key: str,
        initial_status: str = "confirmed",
    ) -> tuple[Booking, str | None]:
        if not idempotency_key.strip():
            raise ValueError("An idempotency key is required.")
        await self._repository.lock_idempotency_key("create", idempotency_key)
        payload = request.model_dump(mode="json")
        fingerprint = self._fingerprint({"source": source, **payload})
        previous = await self._repository.get_idempotency("create", idempotency_key)
        if previous is not None:
            if previous.request_fingerprint != fingerprint or previous.booking_id is None:
                raise BookingIdempotencyConflict
            booking = await self._repository.get_booking(previous.booking_id)
            if booking is None:
                raise BookingNotFound
            token = self._confirmation_token(booking.id, idempotency_key) if public else None
            return booking, token

        await self._repository.expire_holds(request.property_id)
        property_record = await self._repository.get_property(request.property_id)
        if property_record is None:
            raise BookingNotFound
        room_type = await self._repository.get_room_type(request.property_id, request.room_type_id)
        if room_type is None or request.adults + request.children > room_type.max_occupancy:
            raise InvalidBookingRate
        plan = await self._repository.get_rate_plan(room_type.id, request.rate_plan_id)
        if plan is None or plan.currency != property_record.currency:
            raise InvalidBookingRate
        nights = (request.check_out - request.check_in).days
        calendar = await self._repository.get_calendar(plan.id, request.check_in, request.check_out)
        if (
            len(calendar) != nights
            or any(item.is_closed for item in calendar)
            or any(item.currency != property_record.currency for item in calendar)
            or any(
                item.minimum_stay is not None and nights < item.minimum_stay for item in calendar
            )
        ):
            raise InvalidBookingRate

        subtotal = self._money(sum((item.amount for item in calendar), Decimal("0")))
        promotion: BookingPromotion | None = None
        discount = Decimal("0")
        if request.promotion_code:
            promotion = await self._repository.get_promotion(
                property_record.id, request.promotion_code
            )
            if promotion is None:
                raise InvalidPromotion
            discount = self._calculate_discount(subtotal, promotion)
        discount = min(subtotal, self._money(discount))
        taxable_subtotal = subtotal - discount
        tax = self._money(taxable_subtotal * property_record.tax_rate / Decimal("100"))
        total = taxable_subtotal + tax
        guest_data = request.guest
        guest = await self._repository.find_or_create_guest(
            first_name=guest_data.first_name,
            last_name=guest_data.last_name,
            email=guest_data.email,
            phone=guest_data.phone,
            update_existing=not public,
        )
        status = "held" if public else initial_status
        is_temporary_hold = status in ("held", "pending")
        expiry = (
            datetime.now(UTC) + timedelta(minutes=self._hold_minutes) if is_temporary_hold else None
        )
        booking_idempotency = await self._repository.add_idempotency(
            operation="create",
            key=idempotency_key,
            fingerprint=fingerprint,
            booking_id=None,
        )
        try:
            booking = await self._repository.create_booking_records(
                property=property_record,
                room_type=room_type,
                guest=guest,
                check_in=request.check_in,
                check_out=request.check_out,
                adults=request.adults,
                children=request.children,
                status=status,
                source=source,
                amount=total,
                subtotal=subtotal,
                tax=tax,
                discount=discount,
                currency=property_record.currency,
                rate_snapshot={
                    "rate_plan_id": str(plan.id),
                    "rate_plan_name": plan.name,
                    "nightly_rates": [
                        {"date": item.stay_date.isoformat(), "amount": str(item.amount)}
                        for item in calendar
                    ],
                    "tax_rate": str(property_record.tax_rate),
                    "subtotal": str(subtotal),
                    "tax": str(tax),
                    "discount": str(discount),
                },
                promotion_code=promotion.code if promotion else None,
                hold_expires_at=expiry,
                confirmation_token_hash=None,
                special_requests=request.special_requests,
                payment_method=request.payment_method,
            )
        except NoAvailableRoom as exc:
            raise BookingUnavailable from exc
        await self._repository.set_idempotency_booking(booking_idempotency, booking.id)
        confirmation_token: str | None = None
        if public:
            confirmation_token = self._confirmation_token(booking.id, idempotency_key)
            booking.public_confirmation_token_hash = hashlib.sha256(
                confirmation_token.encode()
            ).hexdigest()
        await self._repository.flush()
        if booking.status == "confirmed":
            await post_confirmed_booking_charges(self._database, booking)
        return booking, confirmation_token

    async def confirm_public_booking(self, booking_id: UUID, token: str) -> Booking:
        await self._repository.expire_holds()
        booking = await self._repository.get_booking(booking_id, lock=True)
        if booking is None or booking.public_confirmation_token_hash is None:
            raise BookingNotFound
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        if not hmac.compare_digest(token_hash, booking.public_confirmation_token_hash):
            raise BookingNotFound
        if booking.status != "held":
            raise InvalidBookingTransition
        await self._repository.add_status_history(booking, "confirmed", "Confirmed by guest.")
        await post_confirmed_booking_charges(self._database, booking)
        return booking

    async def transition(
        self, booking_id: UUID, target_status: str, reason: str | None = None
    ) -> Booking:
        if target_status == "confirmed":
            await self._repository.expire_holds()
        booking = await self._repository.get_booking(booking_id, lock=True)
        if booking is None:
            raise BookingNotFound
        if target_status not in _ALLOWED_TRANSITIONS.get(booking.status, set()):
            raise InvalidBookingTransition
        await self._repository.add_status_history(booking, target_status, reason)
        if target_status == "confirmed":
            await post_confirmed_booking_charges(self._database, booking)
        return booking

    async def get_booking(self, booking_id: UUID) -> tuple[Booking, dict[str, Any]]:
        booking = await self._repository.get_booking(booking_id)
        if booking is None:
            raise BookingNotFound
        data = await self._repository.booking_response_data(booking)
        if data is None:
            raise BookingNotFound
        return booking, data

    async def list_bookings(self, property_id: UUID, limit: int = 100) -> list[dict[str, Any]]:
        await self._repository.expire_holds(property_id)
        if await self._repository.get_property(property_id) is None:
            raise BookingNotFound
        bookings = await self._repository.list_bookings(property_id, limit=limit)
        data = []
        for booking in bookings:
            response_data = await self._repository.booking_response_data(booking)
            if response_data is not None:
                data.append(response_data)
        return data

    async def expire_holds(self) -> int:
        return await self._repository.expire_holds()

    async def booking_history(
        self, booking_id: UUID
    ) -> tuple[dict[str, Any], list[BookingStatusHistory], list[dict[str, Any]], Decimal, Decimal]:
        booking, data = await self.get_booking(booking_id)
        history = await self._repository.list_status_history(booking.id)
        payment_history = await self._repository.booking_payment_history(booking.id)
        paid_total = await self._repository.succeeded_payment_total(booking.id)
        outstanding_balance = self._balance_due(booking.total_amount, paid_total)
        return data, history, payment_history, paid_total, outstanding_balance

    async def outstanding_balance(self, booking: Booking) -> Decimal:
        balance = await self._repository.booking_ledger_balance(booking.id)
        return max(Decimal("0.00"), balance)

    @staticmethod
    def _balance_due(total_amount: Decimal, paid_total: Decimal) -> Decimal:
        return max(Decimal("0.00"), total_amount - paid_total)

    async def availability_options(
        self,
        property_id: UUID,
        check_in: date,
        check_out: date,
        adults: int,
        children: int,
        room_type_id: UUID | None = None,
        promotion_code: str | None = None,
    ) -> list[dict[str, Any]]:
        return await self.availability(
            property_id=property_id,
            check_in=check_in,
            check_out=check_out,
            adults=adults,
            children=children,
            room_type_id=room_type_id,
            promotion_code=promotion_code,
        )

    async def register_offline_payment(
        self,
        booking_id: UUID,
        amount: Decimal,
        reference: str | None,
        idempotency_key: str,
    ) -> Payment:
        await self._repository.lock_idempotency_key("offline_payment", idempotency_key)
        fingerprint = self._fingerprint(
            {"booking_id": str(booking_id), "amount": str(amount), "reference": reference}
        )
        previous = await self._repository.get_payment_by_key(idempotency_key)
        if previous is not None:
            if previous.idempotency_fingerprint != fingerprint:
                raise BookingIdempotencyConflict
            return previous
        booking = await self._repository.get_booking(booking_id, lock=True)
        if booking is None:
            raise BookingNotFound
        paid_total = await self._repository.succeeded_payment_total(booking.id)
        outstanding_balance = self._balance_due(booking.total_amount, paid_total)
        if amount > outstanding_balance:
            raise PaymentAmountInvalid(outstanding_balance, booking.currency)
        payment = await self._repository.add_offline_payment(
            booking=booking,
            amount=amount,
            reference=reference,
            key=idempotency_key,
            fingerprint=fingerprint,
        )
        await post_ledger_entry(
            self._database.session,
            self._database.context,
            property_id=booking.property_id,
            guest_id=booking.guest_id,
            booking_id=booking.id,
            payment_id=payment.id,
            entry_type="payment",
            side="credit",
            amount=payment.amount,
            currency=payment.currency,
            description="Offline payment received",
            idempotency_key=f"payment:{payment.id}",
            idempotency_fingerprint=fingerprint,
        )
        return payment

    async def list_guests(self, property_id: UUID, limit: int = 100) -> list[dict[str, Any]]:
        if await self._repository.get_property(property_id) is None:
            raise BookingNotFound
        guests = await self._repository.list_guests(limit=limit)
        return [
            {
                "id": guest.id,
                "first_name": guest.first_name,
                "last_name": guest.last_name,
                "email": guest.normalized_email,
                "phone": guest.phone,
            }
            for guest in guests
        ]

    async def list_public_properties(self) -> list[dict[str, Any]]:
        return await self._repository.list_public_properties()

    async def public_booking_options(self, property_id: UUID) -> list[dict[str, Any]]:
        return await self._repository.list_public_options(property_id)

    async def create_guest(self, guest: Any) -> dict[str, Any]:
        record = await self._repository.create_guest(
            first_name=guest.first_name,
            last_name=guest.last_name,
            email=guest.email,
            phone=guest.phone,
        )
        return {
            "id": record.id,
            "first_name": record.first_name,
            "last_name": record.last_name,
            "email": record.normalized_email,
            "phone": record.phone,
        }

    async def create_promotion(self, values: dict[str, Any]) -> BookingPromotion | None:
        return await self._repository.create_promotion(values)

    async def list_promotions(self, property_id: UUID, limit: int = 100) -> list[BookingPromotion]:
        if await self._repository.get_property(property_id) is None:
            raise BookingNotFound
        return await self._repository.list_promotions(property_id, limit=limit)

    async def update_promotion(
        self, property_id: UUID, promotion_id: UUID, status: str
    ) -> BookingPromotion | None:
        return await self._repository.update_promotion(property_id, promotion_id, status)

    async def get_property(self, property_id: UUID):
        return await self._repository.get_property(property_id)

    async def set_tax_rate(self, property_id: UUID, tax_rate: Decimal):
        return await self._repository.update_property_tax_rate(property_id, tax_rate)
