from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.models import AuditLog, GuestLedgerEntry
from hotel_management.db.tenant import TenantContext

_CENT = Decimal("0.01")


class LedgerIdempotencyConflict(Exception):
    pass


async def post_ledger_entry(
    session: AsyncSession,
    context: TenantContext,
    *,
    property_id: UUID,
    guest_id: UUID,
    entry_type: str,
    side: str,
    amount: Decimal,
    currency: str,
    description: str,
    booking_id: UUID | None = None,
    booking_room_id: UUID | None = None,
    guest_charge_id: UUID | None = None,
    payment_id: UUID | None = None,
    refund_id: UUID | None = None,
    tax_rate_snapshot: Decimal | None = None,
    reason: str | None = None,
    idempotency_key: str | None = None,
    idempotency_fingerprint: str | None = None,
    reversal_of_entry_id: UUID | None = None,
    system_generated: bool = False,
) -> GuestLedgerEntry:
    if not isinstance(amount, Decimal):
        raise TypeError("Ledger amounts must be Decimal values.")
    rounded_amount = amount.quantize(_CENT, rounding=ROUND_HALF_UP)
    if rounded_amount <= 0:
        raise ValueError("A posted ledger amount must be greater than zero.")
    if idempotency_key and not idempotency_fingerprint:
        raise ValueError("An idempotency fingerprint is required with an idempotency key.")
    if not description.strip():
        raise ValueError("A ledger description is required.")

    source_values = {
        "booking_room_id": booking_room_id,
        "guest_charge_id": guest_charge_id,
        "payment_id": payment_id,
        "refund_id": refund_id,
    }
    active_sources = [
        (column, value) for column, value in source_values.items() if value is not None
    ]
    if not active_sources and idempotency_key is None and reversal_of_entry_id is None:
        raise ValueError("Manual ledger entries require an idempotency key.")
    if len(active_sources) > 1:
        raise ValueError("A ledger posting can reference only one source record.")
    if not active_sources and entry_type not in (
        "discount",
        "tax_credit",
        "debit_adjustment",
        "credit_adjustment",
    ):
        raise ValueError("A ledger posting must reference its source record.")
    if (
        entry_type
        in (
            "discount",
            "tax_credit",
            "debit_adjustment",
            "credit_adjustment",
        )
        and not reason
    ):
        raise ValueError("A discount, tax credit, or adjustment requires a reason.")

    lock_scope = (
        f"{context.tenant_id}:ledger:key:{idempotency_key}"
        if idempotency_key
        else (
            f"{context.tenant_id}:ledger:{active_sources[0][0]}:{active_sources[0][1]}:{entry_type}"
        )
        if active_sources
        else f"{context.tenant_id}:ledger:reversal:{reversal_of_entry_id}"
    )
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": lock_scope},
    )

    if idempotency_key:
        existing = await session.scalar(
            select(GuestLedgerEntry).where(
                GuestLedgerEntry.tenant_id == context.tenant_id,
                GuestLedgerEntry.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.idempotency_fingerprint != idempotency_fingerprint:
                raise LedgerIdempotencyConflict
            return existing
    elif active_sources:
        column_name, source_id = active_sources[0]
        source_column = getattr(GuestLedgerEntry, column_name)
        existing = await session.scalar(
            select(GuestLedgerEntry).where(
                GuestLedgerEntry.tenant_id == context.tenant_id,
                source_column == source_id,
                GuestLedgerEntry.entry_type == entry_type,
            )
        )
        if existing is not None:
            return existing
    elif reversal_of_entry_id:
        existing = await session.scalar(
            select(GuestLedgerEntry).where(
                GuestLedgerEntry.tenant_id == context.tenant_id,
                GuestLedgerEntry.reversal_of_entry_id == reversal_of_entry_id,
            )
        )
        if existing is not None:
            return existing

    entry = GuestLedgerEntry(
        tenant_id=context.tenant_id,
        property_id=property_id,
        guest_id=guest_id,
        booking_id=booking_id,
        booking_room_id=booking_room_id,
        guest_charge_id=guest_charge_id,
        payment_id=payment_id,
        refund_id=refund_id,
        entry_type=entry_type,
        side=side,
        amount=rounded_amount,
        currency=currency,
        tax_rate_snapshot=tax_rate_snapshot,
        description=description.strip(),
        reason=reason,
        idempotency_key=idempotency_key,
        idempotency_fingerprint=idempotency_fingerprint,
        reversal_of_entry_id=reversal_of_entry_id,
        created_by_user_id=None if system_generated else context.user_id,
    )
    session.add(entry)
    await session.flush()

    details: dict[str, Any] = {
        "entry_type": entry_type,
        "side": side,
        "amount": str(rounded_amount),
        "currency": currency,
    }
    if active_sources:
        details["source_type"] = active_sources[0][0]
        details["source_id"] = str(active_sources[0][1])
    session.add(
        AuditLog(
            tenant_id=context.tenant_id,
            actor_user_id=None if system_generated else context.user_id,
            action="finance.ledger_entry_posted",
            entity_type="guest_ledger_entry",
            entity_id=entry.id,
            details=details,
            created_by_user_id=None if system_generated else context.user_id,
            updated_by_user_id=None if system_generated else context.user_id,
        )
    )
    await session.flush()
    return entry
