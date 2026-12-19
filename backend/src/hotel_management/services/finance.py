import asyncio
import hashlib
import json
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text, union

from hotel_management.db.financial_ledger import (
    LedgerIdempotencyConflict,
    post_ledger_entry,
)
from hotel_management.db.models import (
    AuditLog,
    Booking,
    BookingRoom,
    Expense,
    ExpenseCategory,
    Guest,
    GuestCharge,
    GuestLedgerEntry,
    Invoice,
    InvoiceItem,
    Payment,
    PaymentWebhookEvent,
    Permission,
    Property,
    Refund,
    RolePermission,
    User,
    UserMembership,
    UserRole,
)
from hotel_management.db.tenant import TenantContext, TenantDatabase
from hotel_management.services.notifications import enqueue_payment_receipt

_CENT = Decimal("0.01")
_INVOICE_TYPES = (
    "room_charge",
    "service_charge",
    "tax",
    "tax_credit",
    "discount",
    "debit_adjustment",
    "credit_adjustment",
)


class FinanceNotFound(Exception):
    pass


class FinanceConflict(Exception):
    pass


class FinanceIdempotencyConflict(Exception):
    pass


class FinanceService:
    def __init__(self, database: TenantDatabase) -> None:
        self._database = database
        self._session = database.session
        self._tenant_id = database.context.tenant_id

    async def capabilities(self) -> list[str]:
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
                UserRole.user_id == self._database.context.user_id,
                UserMembership.status == "active",
                User.status == "active",
                Permission.code.in_(
                    (
                        "finance.read",
                        "finance.manage",
                        "finance.refunds.manage",
                        "finance.invoices.manage",
                        "finance.expenses.manage",
                    )
                ),
            )
            .distinct()
        )
        return list(rows)

    @staticmethod
    def _money(value: Decimal) -> Decimal:
        return value.quantize(_CENT, rounding=ROUND_HALF_UP)

    @staticmethod
    def _fingerprint(value: dict[str, object]) -> str:
        payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    async def _lock_key(self, operation: str, key: str) -> None:
        if not key.strip():
            raise ValueError("An idempotency key is required.")
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
            {"scope": f"{self._tenant_id}:finance:{operation}:{key}"},
        )

    async def _party(
        self,
        property_id: UUID,
        guest_id: UUID,
        booking_id: UUID | None,
    ) -> tuple[Property, Booking | None]:
        property_record = await self._session.scalar(
            select(Property).where(
                Property.tenant_id == self._tenant_id,
                Property.id == property_id,
            )
        )
        guest_exists = await self._session.scalar(
            select(Guest.id).where(
                Guest.tenant_id == self._tenant_id,
                Guest.id == guest_id,
            )
        )
        if property_record is None or guest_exists is None:
            raise FinanceNotFound
        booking = None
        if booking_id is not None:
            booking = await self._session.scalar(
                select(Booking)
                .where(
                    Booking.tenant_id == self._tenant_id,
                    Booking.id == booking_id,
                )
                .with_for_update()
            )
            if (
                booking is None
                or booking.property_id != property_id
                or booking.guest_id != guest_id
            ):
                raise FinanceNotFound
        return property_record, booking

    async def ledger(
        self,
        guest_id: UUID,
        currency: str,
        property_id: UUID | None,
        booking_id: UUID | None,
    ) -> tuple[list[GuestLedgerEntry], Decimal, Decimal]:
        statement = select(GuestLedgerEntry).where(
            GuestLedgerEntry.tenant_id == self._tenant_id,
            GuestLedgerEntry.guest_id == guest_id,
            GuestLedgerEntry.currency == currency,
        )
        if property_id is not None:
            statement = statement.where(GuestLedgerEntry.property_id == property_id)
        if booking_id is not None:
            statement = statement.where(GuestLedgerEntry.booking_id == booking_id)
        rows = list(
            await self._session.scalars(
                statement.order_by(GuestLedgerEntry.occurred_at, GuestLedgerEntry.id)
            )
        )
        debit = sum((row.amount for row in rows if row.side == "debit"), Decimal("0.00"))
        credit = sum((row.amount for row in rows if row.side == "credit"), Decimal("0.00"))
        return rows, debit, credit

    async def guests(self, property_id: UUID) -> list[Guest]:
        property_exists = await self._session.scalar(
            select(Property.id).where(
                Property.tenant_id == self._tenant_id,
                Property.id == property_id,
            )
        )
        if property_exists is None:
            raise FinanceNotFound
        guest_ids = union(
            select(Booking.guest_id).where(
                Booking.tenant_id == self._tenant_id,
                Booking.property_id == property_id,
            ),
            select(GuestCharge.guest_id).where(
                GuestCharge.tenant_id == self._tenant_id,
                GuestCharge.property_id == property_id,
            ),
            select(Payment.guest_id).where(
                Payment.tenant_id == self._tenant_id,
                Payment.property_id == property_id,
            ),
        )
        return list(
            await self._session.scalars(
                select(Guest)
                .where(Guest.tenant_id == self._tenant_id, Guest.id.in_(guest_ids))
                .order_by(Guest.last_name, Guest.first_name, Guest.id)
            )
        )

    async def bookings(self, property_id: UUID) -> list[Booking]:
        return list(
            await self._session.scalars(
                select(Booking)
                .where(
                    Booking.tenant_id == self._tenant_id,
                    Booking.property_id == property_id,
                )
                .order_by(Booking.check_in.desc(), Booking.booking_code)
            )
        )

    async def add_charge(
        self,
        *,
        property_id: UUID,
        guest_id: UUID,
        booking_id: UUID | None,
        charge_code: str,
        description: str,
        quantity: Decimal,
        unit_amount: Decimal,
        idempotency_key: str,
    ) -> GuestCharge:
        await self._lock_key("charge", idempotency_key)
        fingerprint = self._fingerprint(
            {
                "property_id": property_id,
                "guest_id": guest_id,
                "booking_id": booking_id,
                "charge_code": charge_code,
                "description": description,
                "quantity": quantity,
                "unit_amount": unit_amount,
            }
        )
        existing = await self._session.scalar(
            select(GuestCharge).where(
                GuestCharge.tenant_id == self._tenant_id,
                GuestCharge.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.idempotency_fingerprint != fingerprint:
                raise FinanceIdempotencyConflict
            return existing
        property_record, booking = await self._party(property_id, guest_id, booking_id)
        if booking is not None and booking.status not in ("confirmed", "checked_in"):
            raise FinanceConflict(
                "Charges can only be posted for confirmed or checked-in bookings."
            )
        currency = booking.currency if booking is not None else property_record.currency
        subtotal = self._money(quantity * unit_amount)
        if subtotal <= 0:
            raise FinanceConflict("The rounded charge subtotal must be positive.")
        tax_rate = property_record.tax_rate
        tax_amount = self._money(subtotal * tax_rate / Decimal("100"))
        charge = GuestCharge(
            tenant_id=self._tenant_id,
            property_id=property_id,
            guest_id=guest_id,
            booking_id=booking_id,
            charge_code=charge_code,
            description=description,
            quantity=quantity,
            unit_amount=unit_amount,
            tax_amount=tax_amount,
            tax_rate_snapshot=tax_rate,
            currency=currency,
            occurred_at=datetime.now(UTC),
            status="posted",
            idempotency_key=idempotency_key,
            idempotency_fingerprint=fingerprint,
            created_by_user_id=self._database.context.user_id,
        )
        self._session.add(charge)
        await self._session.flush()
        await post_ledger_entry(
            self._session,
            self._database.context,
            property_id=property_id,
            guest_id=guest_id,
            booking_id=booking_id,
            guest_charge_id=charge.id,
            entry_type="service_charge",
            side="debit",
            amount=subtotal,
            currency=currency,
            description=description,
        )
        if tax_amount > 0:
            await post_ledger_entry(
                self._session,
                self._database.context,
                property_id=property_id,
                guest_id=guest_id,
                booking_id=booking_id,
                guest_charge_id=charge.id,
                entry_type="tax",
                side="debit",
                amount=tax_amount,
                currency=currency,
                tax_rate_snapshot=tax_rate,
                description=f"Tax on {description}",
            )
        return charge

    async def add_discount(
        self,
        *,
        property_id: UUID,
        guest_id: UUID,
        booking_id: UUID | None,
        amount: Decimal,
        currency: str,
        reason: str,
        idempotency_key: str,
    ) -> list[GuestLedgerEntry]:
        await self._lock_key("discount", idempotency_key)
        fingerprint = self._fingerprint(
            {
                "property_id": property_id,
                "guest_id": guest_id,
                "booking_id": booking_id,
                "amount": amount,
                "currency": currency,
                "reason": reason,
            }
        )
        existing = await self._session.scalar(
            select(GuestLedgerEntry).where(
                GuestLedgerEntry.tenant_id == self._tenant_id,
                GuestLedgerEntry.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.idempotency_fingerprint != fingerprint:
                raise FinanceIdempotencyConflict
            entries = [existing]
            tax_entry = await self._session.scalar(
                select(GuestLedgerEntry).where(
                    GuestLedgerEntry.tenant_id == self._tenant_id,
                    GuestLedgerEntry.idempotency_key == f"{idempotency_key}:tax",
                )
            )
            if tax_entry is not None:
                entries.append(tax_entry)
            return entries
        property_record, booking = await self._party(property_id, guest_id, booking_id)
        expected_currency = booking.currency if booking is not None else property_record.currency
        if currency != expected_currency:
            raise FinanceConflict("The discount currency must match the property or booking.")
        await self._lock_key(
            "guest-discount",
            f"{guest_id}:{property_id}:{booking_id or 'all'}:{currency}",
        )
        base_statement = select(GuestLedgerEntry).where(
            GuestLedgerEntry.tenant_id == self._tenant_id,
            GuestLedgerEntry.property_id == property_id,
            GuestLedgerEntry.guest_id == guest_id,
            GuestLedgerEntry.currency == currency,
        )
        if booking_id is not None:
            base_statement = base_statement.where(GuestLedgerEntry.booking_id == booking_id)
        prior_entries = list(await self._session.scalars(base_statement.with_for_update()))
        undiscounted = sum(
            (
                entry.amount
                if entry.entry_type in ("room_charge", "service_charge")
                else -entry.amount
                for entry in prior_entries
                if entry.entry_type in ("room_charge", "service_charge", "discount")
            ),
            Decimal("0.00"),
        )
        discount = self._money(amount)
        if discount > undiscounted:
            raise FinanceConflict("Discount cannot exceed the remaining guest charge subtotal.")
        rate = property_record.tax_rate
        if booking is not None:
            booking_room = await self._session.scalar(
                select(BookingRoom)
                .where(
                    BookingRoom.tenant_id == self._tenant_id,
                    BookingRoom.booking_id == booking.id,
                )
                .order_by(BookingRoom.line_number)
                .limit(1)
            )
            if booking_room is not None:
                rate = Decimal(str(booking_room.rate_snapshot.get("tax_rate", rate)))
        tax_credit = self._money(discount * rate / Decimal("100"))
        available_tax = sum(
            (
                entry.amount if entry.entry_type == "tax" else -entry.amount
                for entry in prior_entries
                if entry.entry_type in ("tax", "tax_credit")
            ),
            Decimal("0.00"),
        )
        if tax_credit > available_tax:
            raise FinanceConflict("Tax reduction cannot exceed tax previously posted.")
        entries = [
            await post_ledger_entry(
                self._session,
                self._database.context,
                property_id=property_id,
                guest_id=guest_id,
                booking_id=booking_id,
                entry_type="discount",
                side="credit",
                amount=discount,
                currency=currency,
                description="Guest discount",
                reason=reason,
                idempotency_key=idempotency_key,
                idempotency_fingerprint=fingerprint,
            )
        ]
        if tax_credit > 0:
            tax_fingerprint = self._fingerprint(
                {"parent_fingerprint": fingerprint, "tax_credit": tax_credit}
            )
            entries.append(
                await post_ledger_entry(
                    self._session,
                    self._database.context,
                    property_id=property_id,
                    guest_id=guest_id,
                    booking_id=booking_id,
                    entry_type="tax_credit",
                    side="credit",
                    amount=tax_credit,
                    currency=currency,
                    tax_rate_snapshot=rate,
                    description="Tax reduction for guest discount",
                    reason=reason,
                    idempotency_key=f"{idempotency_key}:tax",
                    idempotency_fingerprint=tax_fingerprint,
                )
            )
        return entries

    async def add_adjustment(
        self,
        *,
        property_id: UUID,
        guest_id: UUID,
        booking_id: UUID | None,
        amount: Decimal,
        currency: str,
        direction: str,
        reason: str,
        idempotency_key: str,
    ) -> GuestLedgerEntry:
        await self._lock_key("adjustment", idempotency_key)
        fingerprint = self._fingerprint(
            {
                "property_id": property_id,
                "guest_id": guest_id,
                "booking_id": booking_id,
                "amount": amount,
                "currency": currency,
                "direction": direction,
                "reason": reason,
            }
        )
        property_record, booking = await self._party(property_id, guest_id, booking_id)
        expected_currency = booking.currency if booking is not None else property_record.currency
        if currency != expected_currency:
            raise FinanceConflict("The adjustment currency must match the property or booking.")
        entry_type = "debit_adjustment" if direction == "debit" else "credit_adjustment"
        try:
            return await post_ledger_entry(
                self._session,
                self._database.context,
                property_id=property_id,
                guest_id=guest_id,
                booking_id=booking_id,
                entry_type=entry_type,
                side=direction,
                amount=self._money(amount),
                currency=currency,
                description="Guest account adjustment",
                reason=reason,
                idempotency_key=idempotency_key,
                idempotency_fingerprint=fingerprint,
            )
        except LedgerIdempotencyConflict as exc:
            raise FinanceIdempotencyConflict from exc

    async def reverse_ledger_entry(self, entry_id: UUID, reason: str) -> GuestLedgerEntry:
        original = await self._session.scalar(
            select(GuestLedgerEntry)
            .where(
                GuestLedgerEntry.tenant_id == self._tenant_id,
                GuestLedgerEntry.id == entry_id,
            )
            .with_for_update()
        )
        if original is None:
            raise FinanceNotFound
        if original.entry_type in ("payment", "payment_refund"):
            raise FinanceConflict("Payments and refunds must be corrected through a refund.")
        entry_type = "debit_adjustment" if original.side == "credit" else "credit_adjustment"
        return await post_ledger_entry(
            self._session,
            self._database.context,
            property_id=original.property_id,
            guest_id=original.guest_id,
            booking_id=original.booking_id,
            entry_type=entry_type,
            side="debit" if original.side == "credit" else "credit",
            amount=original.amount,
            currency=original.currency,
            description=f"Reversal of ledger entry {original.id}",
            reason=reason,
            reversal_of_entry_id=original.id,
        )

    async def add_payment(
        self,
        *,
        property_id: UUID,
        guest_id: UUID,
        booking_id: UUID | None,
        invoice_id: UUID | None,
        amount: Decimal,
        currency: str,
        reference: str | None,
        idempotency_key: str,
    ) -> Payment:
        await self._lock_key("payment", idempotency_key)
        fingerprint = self._fingerprint(
            {
                "property_id": property_id,
                "guest_id": guest_id,
                "booking_id": booking_id,
                "invoice_id": invoice_id,
                "amount": amount,
                "currency": currency,
                "reference": reference,
            }
        )
        existing = await self._session.scalar(
            select(Payment).where(
                Payment.tenant_id == self._tenant_id,
                Payment.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.idempotency_fingerprint != fingerprint:
                raise FinanceIdempotencyConflict
            return existing
        property_record, booking = await self._party(property_id, guest_id, booking_id)
        expected_currency = booking.currency if booking is not None else property_record.currency
        invoice = None
        if invoice_id is not None:
            invoice = await self._session.scalar(
                select(Invoice)
                .where(
                    Invoice.tenant_id == self._tenant_id,
                    Invoice.id == invoice_id,
                )
                .with_for_update()
            )
            if (
                invoice is None
                or invoice.property_id != property_id
                or invoice.guest_id != guest_id
                or invoice.currency != currency
                or invoice.status != "issued"
                or (booking_id is not None and invoice.booking_id != booking_id)
            ):
                raise FinanceNotFound
            expected_currency = invoice.currency
            if booking_id is None:
                booking_id = invoice.booking_id
            elif invoice.booking_id != booking_id:
                raise FinanceConflict("Payment booking does not match the invoice booking.")
            payments_total = await self._session.scalar(
                select(func.coalesce(func.sum(Payment.amount), 0)).where(
                    Payment.tenant_id == self._tenant_id,
                    Payment.invoice_id == invoice.id,
                    Payment.status == "succeeded",
                )
            )
            refunds_total = await self._session.scalar(
                select(func.coalesce(func.sum(Refund.amount), 0))
                .join(Payment, Payment.id == Refund.payment_id)
                .where(
                    Refund.tenant_id == self._tenant_id,
                    Payment.invoice_id == invoice.id,
                    Refund.status == "succeeded",
                )
            )
            outstanding = (
                invoice.total - (payments_total or Decimal("0")) + (refunds_total or Decimal("0"))
            )
            if amount > outstanding:
                raise FinanceConflict("Payment exceeds the invoice's outstanding balance.")
        if currency != expected_currency:
            raise FinanceConflict("Payment currency must match the property, booking, or invoice.")

        payment = Payment(
            tenant_id=self._tenant_id,
            property_id=property_id,
            guest_id=guest_id,
            booking_id=booking_id,
            invoice_id=invoice_id,
            provider="offline",
            provider_reference=reference,
            idempotency_key=idempotency_key,
            idempotency_fingerprint=fingerprint,
            amount=self._money(amount),
            currency=currency,
            status="succeeded",
            paid_at=datetime.now(UTC),
            created_by_user_id=self._database.context.user_id,
        )
        self._session.add(payment)
        await self._session.flush()
        await post_ledger_entry(
            self._session,
            self._database.context,
            property_id=property_id,
            guest_id=guest_id,
            booking_id=booking_id,
            payment_id=payment.id,
            entry_type="payment",
            side="credit",
            amount=payment.amount,
            currency=currency,
            description="Payment received",
            idempotency_key=f"payment:{payment.id}",
            idempotency_fingerprint=fingerprint,
        )
        return payment

    async def create_online_checkout(
        self,
        *,
        property_id: UUID,
        guest_id: UUID,
        booking_id: UUID | None,
        invoice_id: UUID | None,
        amount: Decimal,
        currency: str,
        idempotency_key: str,
        success_url: str,
        cancel_url: str,
    ) -> tuple[Payment, str, str]:
        await self._lock_key("online_checkout", idempotency_key)
        fingerprint = self._fingerprint(
            {
                "property_id": property_id,
                "guest_id": guest_id,
                "booking_id": booking_id,
                "invoice_id": invoice_id,
                "amount": amount,
                "currency": currency,
            }
        )
        existing = await self._session.scalar(
            select(Payment).where(
                Payment.tenant_id == self._tenant_id,
                Payment.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.idempotency_fingerprint != fingerprint:
                raise FinanceIdempotencyConflict
            if existing.provider_reference:
                import stripe

                session = await asyncio.to_thread(
                    stripe.checkout.Session.retrieve,
                    existing.provider_reference,
                )
                return existing, str(session.url), str(session.id)
            raise FinanceConflict("The existing checkout session is incomplete.")

        property_record, booking = await self._party(property_id, guest_id, booking_id)
        expected_currency = booking.currency if booking is not None else property_record.currency
        invoice = None
        if invoice_id is not None:
            invoice = await self._session.scalar(
                select(Invoice).where(
                    Invoice.tenant_id == self._tenant_id,
                    Invoice.id == invoice_id,
                )
            )
            if (
                invoice is None
                or invoice.property_id != property_id
                or invoice.guest_id != guest_id
                or invoice.currency != currency
                or invoice.status != "issued"
                or (booking_id is not None and invoice.booking_id != booking_id)
            ):
                raise FinanceNotFound
            expected_currency = invoice.currency
            if booking_id is None:
                booking_id = invoice.booking_id
        if currency != expected_currency:
            raise FinanceConflict("Payment currency must match the property, booking, or invoice.")

        import stripe

        money = self._money(amount)
        session = await asyncio.to_thread(
            stripe.checkout.Session.create,
            mode="payment",
            client_reference_id=str(self._tenant_id),
            success_url=success_url,
            cancel_url=cancel_url,
            line_items=[
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": currency.lower(),
                        "unit_amount": int(money * 100),
                        "product_data": {"name": "Hotel stay payment"},
                    },
                }
            ],
            metadata={
                "tenant_id": str(self._tenant_id),
                "property_id": str(property_id),
                "guest_id": str(guest_id),
                "booking_id": str(booking_id) if booking_id else "",
                "invoice_id": str(invoice_id) if invoice_id else "",
            },
        )

        payment = Payment(
            tenant_id=self._tenant_id,
            property_id=property_id,
            guest_id=guest_id,
            booking_id=booking_id,
            invoice_id=invoice_id,
            provider="stripe",
            provider_reference=session.id,
            idempotency_key=idempotency_key,
            idempotency_fingerprint=fingerprint,
            amount=money,
            currency=currency,
            status="pending",
            created_by_user_id=self._database.context.user_id,
        )
        self._session.add(payment)
        await self._session.flush()
        return payment, str(session.url), str(session.id)

    async def refund_payment(
        self,
        payment_id: UUID,
        *,
        amount: Decimal,
        reason: str,
        idempotency_key: str,
    ) -> Refund:
        await self._lock_key("refund", idempotency_key)
        fingerprint = self._fingerprint(
            {"payment_id": payment_id, "amount": amount, "reason": reason}
        )
        existing = await self._session.scalar(
            select(Refund).where(
                Refund.tenant_id == self._tenant_id,
                Refund.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.idempotency_fingerprint != fingerprint:
                raise FinanceIdempotencyConflict
            return existing
        payment = await self._session.scalar(
            select(Payment)
            .where(
                Payment.tenant_id == self._tenant_id,
                Payment.id == payment_id,
            )
            .with_for_update()
        )
        if payment is None:
            raise FinanceNotFound
        if payment.status != "succeeded":
            raise FinanceConflict("Only captured payments can be refunded.")
        previously_refunded = await self._session.scalar(
            select(func.coalesce(func.sum(Refund.amount), 0)).where(
                Refund.tenant_id == self._tenant_id,
                Refund.payment_id == payment.id,
                Refund.status == "succeeded",
            )
        )
        refund_amount = self._money(amount)
        if refund_amount > payment.amount - (previously_refunded or Decimal("0")):
            raise FinanceConflict("Cumulative refunds cannot exceed the captured payment.")
        if payment.provider == "stripe":
            import stripe

            checkout_session = await asyncio.to_thread(
                stripe.checkout.Session.retrieve,
                payment.provider_reference,
            )
            payment_intent = getattr(checkout_session, "payment_intent", None)
            if not payment_intent:
                raise FinanceConflict("The Stripe payment intent is not available for refund.")
            await asyncio.to_thread(
                stripe.Refund.create,
                payment_intent=payment_intent,
                amount=int(refund_amount * 100),
                reason="requested_by_customer",
                idempotency_key=f"refund:{self._tenant_id}:{idempotency_key}",
            )
        refund = Refund(
            tenant_id=self._tenant_id,
            payment_id=payment.id,
            provider=payment.provider,
            amount=refund_amount,
            currency=payment.currency,
            status="succeeded",
            idempotency_key=idempotency_key,
            idempotency_fingerprint=fingerprint,
            reason=reason,
            refunded_at=datetime.now(UTC),
            created_by_user_id=self._database.context.user_id,
        )
        self._session.add(refund)
        await self._session.flush()
        await post_ledger_entry(
            self._session,
            self._database.context,
            property_id=payment.property_id,
            guest_id=payment.guest_id,
            booking_id=payment.booking_id,
            refund_id=refund.id,
            entry_type="payment_refund",
            side="debit",
            amount=refund.amount,
            currency=refund.currency,
            description="Payment refund",
            reason=reason,
            idempotency_key=f"refund:{refund.id}",
            idempotency_fingerprint=fingerprint,
        )
        return refund

    async def create_invoice(
        self,
        *,
        property_id: UUID,
        guest_id: UUID,
        booking_id: UUID | None,
        currency: str,
        due_at: datetime | None,
    ) -> Invoice:
        property_record, booking = await self._party(property_id, guest_id, booking_id)
        expected_currency = booking.currency if booking is not None else property_record.currency
        if currency != expected_currency:
            raise FinanceConflict("Invoice currency must match the property or booking.")
        previously_invoiced = select(InvoiceItem.guest_ledger_entry_id).where(
            InvoiceItem.tenant_id == self._tenant_id,
            InvoiceItem.guest_ledger_entry_id.is_not(None),
        )
        statement = select(GuestLedgerEntry).where(
            GuestLedgerEntry.tenant_id == self._tenant_id,
            GuestLedgerEntry.property_id == property_id,
            GuestLedgerEntry.guest_id == guest_id,
            GuestLedgerEntry.currency == currency,
            GuestLedgerEntry.entry_type.in_(_INVOICE_TYPES),
            GuestLedgerEntry.id.not_in(previously_invoiced),
        )
        if booking_id is not None:
            statement = statement.where(GuestLedgerEntry.booking_id == booking_id)
        entries = list(
            await self._session.scalars(
                statement.order_by(
                    GuestLedgerEntry.occurred_at, GuestLedgerEntry.id
                ).with_for_update()
            )
        )
        if not entries:
            raise FinanceConflict("There are no uninvoiced guest-ledger entries.")
        if len(entries) > 32767:
            raise FinanceConflict("Too many ledger entries to fit on one invoice.")
        subtotal = sum(
            (
                entry.amount if entry.side == "debit" else -entry.amount
                for entry in entries
                if entry.entry_type not in ("tax", "tax_credit")
            ),
            Decimal("0.00"),
        )
        tax_total = sum(
            (
                entry.amount if entry.side == "debit" else -entry.amount
                for entry in entries
                if entry.entry_type in ("tax", "tax_credit")
            ),
            Decimal("0.00"),
        )
        total = subtotal + tax_total
        if subtotal < 0 or tax_total < 0 or total <= 0:
            raise FinanceConflict("Invoice total must be positive.")
        now = datetime.now(UTC)
        invoice = Invoice(
            tenant_id=self._tenant_id,
            property_id=property_id,
            guest_id=guest_id,
            booking_id=booking_id,
            invoice_number=f"INV-{now:%Y%m%d}-{uuid4().hex[:12].upper()}",
            status="issued",
            issued_at=now,
            due_at=due_at,
            currency=currency,
            subtotal=subtotal,
            tax_total=tax_total,
            total=total,
            created_by_user_id=self._database.context.user_id,
            updated_by_user_id=self._database.context.user_id,
        )
        self._session.add(invoice)
        await self._session.flush()
        for line_number, entry in enumerate(entries, start=1):
            is_tax = entry.entry_type in ("tax", "tax_credit")
            self._session.add(
                InvoiceItem(
                    tenant_id=self._tenant_id,
                    invoice_id=invoice.id,
                    guest_charge_id=entry.guest_charge_id,
                    guest_ledger_entry_id=entry.id,
                    entry_type=entry.entry_type,
                    is_credit=entry.side == "credit",
                    line_number=line_number,
                    description=entry.description,
                    quantity=Decimal("1.000"),
                    unit_amount=Decimal("0.00") if is_tax else entry.amount,
                    tax_amount=entry.amount if is_tax else Decimal("0.00"),
                    currency=currency,
                    created_by_user_id=self._database.context.user_id,
                )
            )
        await self._session.flush()

        unallocated_payments = await self._session.scalars(
            select(Payment)
            .where(
                Payment.tenant_id == self._tenant_id,
                Payment.property_id == property_id,
                Payment.guest_id == guest_id,
                Payment.currency == currency,
                Payment.status == "succeeded",
                Payment.invoice_id.is_(None),
                Payment.booking_id == booking_id if booking_id is not None else True,
            )
            .order_by(Payment.paid_at, Payment.id)
            .with_for_update()
        )
        remaining = total
        for payment in unallocated_payments:
            if payment.amount > remaining:
                continue
            payment.invoice_id = invoice.id
            remaining -= payment.amount
            if remaining <= 0:
                break
        await self._session.flush()
        return invoice

    async def invoice_detail(self, invoice_id: UUID) -> tuple[Invoice, list[InvoiceItem]]:
        invoice = await self._session.scalar(
            select(Invoice).where(
                Invoice.tenant_id == self._tenant_id,
                Invoice.id == invoice_id,
            )
        )
        if invoice is None:
            raise FinanceNotFound
        items = list(
            await self._session.scalars(
                select(InvoiceItem)
                .where(
                    InvoiceItem.tenant_id == self._tenant_id,
                    InvoiceItem.invoice_id == invoice_id,
                )
                .order_by(InvoiceItem.line_number)
            )
        )
        return invoice, items

    async def invoices(self, property_id: UUID) -> list[Invoice]:
        return list(
            await self._session.scalars(
                select(Invoice)
                .where(
                    Invoice.tenant_id == self._tenant_id,
                    Invoice.property_id == property_id,
                )
                .order_by(Invoice.issued_at.desc(), Invoice.id)
            )
        )

    async def payments(self, property_id: UUID) -> list[Payment]:
        return list(
            await self._session.scalars(
                select(Payment)
                .where(
                    Payment.tenant_id == self._tenant_id,
                    Payment.property_id == property_id,
                )
                .order_by(Payment.paid_at.desc(), Payment.id)
            )
        )

    async def create_expense_category(self, code: str, name: str) -> ExpenseCategory:
        category = ExpenseCategory(
            tenant_id=self._tenant_id,
            code=code,
            name=name,
            is_active=True,
            created_by_user_id=self._database.context.user_id,
            updated_by_user_id=self._database.context.user_id,
        )
        self._session.add(category)
        await self._session.flush()
        return category

    async def expense_categories(self) -> list[ExpenseCategory]:
        return list(
            await self._session.scalars(
                select(ExpenseCategory)
                .where(ExpenseCategory.tenant_id == self._tenant_id)
                .order_by(ExpenseCategory.code)
            )
        )

    async def create_expense(
        self,
        *,
        property_id: UUID,
        category_id: UUID,
        description: str,
        amount: Decimal,
        currency: str,
        expense_date: date,
        vendor_name: str | None,
        reference: str | None,
        idempotency_key: str,
    ) -> Expense:
        await self._lock_key("expense", idempotency_key)
        fingerprint = self._fingerprint(
            {
                "property_id": property_id,
                "category_id": category_id,
                "description": description,
                "amount": amount,
                "currency": currency,
                "expense_date": expense_date,
                "vendor_name": vendor_name,
                "reference": reference,
            }
        )
        existing = await self._session.scalar(
            select(Expense).where(
                Expense.tenant_id == self._tenant_id,
                Expense.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.idempotency_fingerprint != fingerprint:
                raise FinanceIdempotencyConflict
            return existing
        property_record = await self._session.scalar(
            select(Property).where(
                Property.tenant_id == self._tenant_id,
                Property.id == property_id,
            )
        )
        category = await self._session.scalar(
            select(ExpenseCategory).where(
                ExpenseCategory.tenant_id == self._tenant_id,
                ExpenseCategory.id == category_id,
                ExpenseCategory.is_active.is_(True),
            )
        )
        if property_record is None or category is None:
            raise FinanceNotFound
        if currency != property_record.currency:
            raise FinanceConflict("Expense currency must match the property's currency.")
        expense = Expense(
            tenant_id=self._tenant_id,
            property_id=property_id,
            category_id=category_id,
            description=description,
            amount=self._money(amount),
            currency=currency,
            expense_date=expense_date,
            vendor_name=vendor_name,
            reference=reference,
            status="posted",
            idempotency_key=idempotency_key,
            idempotency_fingerprint=fingerprint,
            created_by_user_id=self._database.context.user_id,
            updated_by_user_id=self._database.context.user_id,
        )
        self._session.add(expense)
        await self._session.flush()
        self._session.add(
            AuditLog(
                tenant_id=self._tenant_id,
                actor_user_id=self._database.context.user_id,
                action="finance.property_expense_posted",
                entity_type="expense",
                entity_id=expense.id,
                details={
                    "amount": str(expense.amount),
                    "currency": expense.currency,
                    "category_id": str(category_id),
                },
                created_by_user_id=self._database.context.user_id,
                updated_by_user_id=self._database.context.user_id,
            )
        )
        return expense

    async def reverse_expense(self, expense_id: UUID, reason: str) -> Expense:
        original = await self._session.scalar(
            select(Expense)
            .where(
                Expense.tenant_id == self._tenant_id,
                Expense.id == expense_id,
            )
            .with_for_update()
        )
        if original is None:
            raise FinanceNotFound
        existing = await self._session.scalar(
            select(Expense).where(
                Expense.tenant_id == self._tenant_id,
                Expense.reversal_of_expense_id == expense_id,
            )
        )
        if existing is not None:
            raise FinanceConflict("This property expense has already been reversed.")
        if original.status != "posted":
            raise FinanceConflict("Only posted expenses can be reversed.")
        property_record = await self._session.scalar(
            select(Property).where(
                Property.tenant_id == self._tenant_id,
                Property.id == original.property_id,
            )
        )
        if property_record is None:
            raise FinanceNotFound
        reversal = Expense(
            tenant_id=self._tenant_id,
            property_id=original.property_id,
            category_id=original.category_id,
            description=f"Reversal: {reason}",
            amount=original.amount,
            currency=original.currency,
            expense_date=datetime.now(ZoneInfo(property_record.timezone)).date(),
            vendor_name=original.vendor_name,
            reference=original.reference,
            status="posted",
            reversal_of_expense_id=original.id,
            created_by_user_id=self._database.context.user_id,
            updated_by_user_id=self._database.context.user_id,
        )
        self._session.add(reversal)
        await self._session.flush()
        self._session.add(
            AuditLog(
                tenant_id=self._tenant_id,
                actor_user_id=self._database.context.user_id,
                action="finance.property_expense_reversed",
                entity_type="expense",
                entity_id=reversal.id,
                reason=reason,
                details={"reversal_of_expense_id": str(original.id)},
                created_by_user_id=self._database.context.user_id,
                updated_by_user_id=self._database.context.user_id,
            )
        )
        return reversal

    async def expenses(self, property_id: UUID) -> list[Expense]:
        return list(
            await self._session.scalars(
                select(Expense)
                .where(
                    Expense.tenant_id == self._tenant_id,
                    Expense.property_id == property_id,
                )
                .order_by(Expense.expense_date.desc(), Expense.id)
            )
        )

    async def report(
        self,
        property_id: UUID,
        from_date: date,
        through_date: date,
    ) -> list[dict[str, Decimal | str]]:
        property_record = await self._session.scalar(
            select(Property).where(
                Property.tenant_id == self._tenant_id,
                Property.id == property_id,
            )
        )
        if property_record is None:
            raise FinanceNotFound
        zone = ZoneInfo(property_record.timezone)
        start = datetime.combine(from_date, time.min, tzinfo=zone).astimezone(UTC)
        end = datetime.combine(through_date + timedelta(days=1), time.min, tzinfo=zone).astimezone(
            UTC
        )
        entries = list(
            await self._session.scalars(
                select(GuestLedgerEntry).where(
                    GuestLedgerEntry.tenant_id == self._tenant_id,
                    GuestLedgerEntry.property_id == property_id,
                    GuestLedgerEntry.occurred_at < end,
                )
            )
        )
        expenses = list(
            await self._session.scalars(
                select(Expense).where(
                    Expense.tenant_id == self._tenant_id,
                    Expense.property_id == property_id,
                    Expense.expense_date >= from_date,
                    Expense.expense_date <= through_date,
                    Expense.status == "posted",
                )
            )
        )
        values: dict[str, dict[str, Decimal]] = {}
        names = (
            "room_charges",
            "additional_services",
            "taxes",
            "discounts",
            "payments",
            "refunds",
            "adjustments_debit",
            "adjustments_credit",
            "receivable_balance",
            "property_expenses",
        )
        for entry in entries:
            if entry.occurred_at >= end:
                continue
            currency_values = values.setdefault(
                entry.currency, {name: Decimal("0.00") for name in names}
            )
            signed_balance = entry.amount if entry.side == "debit" else -entry.amount
            currency_values["receivable_balance"] += signed_balance
            if entry.occurred_at < start:
                continue
            if entry.entry_type == "room_charge":
                currency_values["room_charges"] += entry.amount
            elif entry.entry_type == "service_charge":
                currency_values["additional_services"] += entry.amount
            elif entry.entry_type in ("tax", "tax_credit"):
                currency_values["taxes"] += signed_balance
            elif entry.entry_type == "discount":
                currency_values["discounts"] += entry.amount
            elif entry.entry_type == "payment":
                currency_values["payments"] += entry.amount
            elif entry.entry_type == "payment_refund":
                currency_values["refunds"] += entry.amount
            elif entry.entry_type == "debit_adjustment":
                currency_values["adjustments_debit"] += entry.amount
            elif entry.entry_type == "credit_adjustment":
                currency_values["adjustments_credit"] += entry.amount
        for expense in expenses:
            currency_values = values.setdefault(
                expense.currency, {name: Decimal("0.00") for name in names}
            )
            currency_values["property_expenses"] += (
                -expense.amount if expense.reversal_of_expense_id is not None else expense.amount
            )
        values.setdefault(property_record.currency, {name: Decimal("0.00") for name in names})
        return [{"currency": currency, **items} for currency, items in sorted(values.items())]


async def process_payment_webhook(
    session,
    *,
    payload: dict[str, object],
    payload_sha256: str,
) -> bool:
    tenant_id = payload["tenant_id"]
    if not isinstance(tenant_id, UUID):
        raise ValueError("The verified webhook must contain a tenant UUID.")
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )
    provider = str(payload["provider"])
    event_id = str(payload["event_id"])
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": f"payment-webhook:{provider}:{event_id}"},
    )
    event = await session.scalar(
        select(PaymentWebhookEvent).where(
            PaymentWebhookEvent.tenant_id == tenant_id,
            PaymentWebhookEvent.provider == provider,
            PaymentWebhookEvent.provider_event_id == event_id,
        )
    )
    if event is not None:
        if event.payload_sha256 != payload_sha256:
            raise FinanceConflict("A webhook event ID was replayed with different content.")
        return False

    payment = await session.scalar(
        select(Payment)
        .where(
            Payment.tenant_id == tenant_id,
            Payment.provider == provider,
            Payment.provider_reference == str(payload["provider_reference"]),
        )
        .with_for_update()
    )
    if payment is None:
        raise FinanceNotFound
    amount = payload["amount"]
    if (
        not isinstance(amount, Decimal)
        or payment.amount != amount
        or payment.currency != payload["currency"]
    ):
        raise FinanceConflict("Webhook amount or currency does not match the payment.")
    event_type = str(payload["event_type"])
    if event_type == "payment.succeeded":
        if payment.status != "succeeded":
            payment.status = "succeeded"
            payment.paid_at = datetime.now(UTC)
            context = TenantContext(user_id=UUID(int=0), tenant_id=tenant_id, company_id=None)
            await post_ledger_entry(
                session,
                context,
                property_id=payment.property_id,
                guest_id=payment.guest_id,
                booking_id=payment.booking_id,
                payment_id=payment.id,
                entry_type="payment",
                side="credit",
                amount=payment.amount,
                currency=payment.currency,
                description="Provider payment captured",
                idempotency_key=f"payment:{payment.id}",
                idempotency_fingerprint=hashlib.sha256(
                    f"{payment.id}:{payment.amount}:{payment.currency}".encode()
                ).hexdigest(),
                system_generated=True,
            )
            await enqueue_payment_receipt(
                TenantDatabase(
                    session=session,
                    context=TenantContext(
                        user_id=UUID(int=0),
                        tenant_id=tenant_id,
                        company_id=None,
                    ),
                ),
                payment,
            )
    elif event_type == "payment.failed" and payment.status not in ("succeeded", "failed"):
        payment.status = "failed"

    session.add(
        PaymentWebhookEvent(
            tenant_id=tenant_id,
            payment_id=payment.id,
            provider=provider,
            provider_event_id=event_id,
            event_type=event_type,
            payload_sha256=payload_sha256,
        )
    )
    await session.flush()
    return True
