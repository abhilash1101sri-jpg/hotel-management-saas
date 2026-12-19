from uuid import UUID

from sqlalchemy.dialects.postgresql import insert

from hotel_management.db.models import Booking, NotificationOutbox, Payment, Refund
from hotel_management.db.tenant import TenantDatabase


async def enqueue_booking_notification(
    database: TenantDatabase,
    booking: Booking,
    event_type: str,
) -> None:
    if event_type not in {"booking_confirmation", "booking_cancellation", "arrival_reminder"}:
        raise ValueError("Unsupported booking notification type.")
    await _enqueue(
        database,
        property_id=booking.property_id,
        event_type=event_type,
        idempotency_key=f"{event_type}:{booking.id}",
        booking_id=booking.id,
    )


async def enqueue_payment_receipt(database: TenantDatabase, payment: Payment) -> None:
    await _enqueue(
        database,
        property_id=payment.property_id,
        event_type="payment_receipt",
        idempotency_key=f"payment_receipt:{payment.id}",
        payment_id=payment.id,
    )


async def enqueue_refund_confirmation(
    database: TenantDatabase, refund: Refund, payment: Payment
) -> None:
    await _enqueue(
        database,
        property_id=payment.property_id,
        event_type="refund_confirmation",
        idempotency_key=f"refund_confirmation:{refund.id}",
        refund_id=refund.id,
    )


async def _enqueue(
    database: TenantDatabase,
    *,
    property_id: UUID,
    event_type: str,
    idempotency_key: str,
    booking_id: UUID | None = None,
    payment_id: UUID | None = None,
    refund_id: UUID | None = None,
) -> None:
    await database.session.execute(
        insert(NotificationOutbox)
        .values(
            tenant_id=database.context.tenant_id,
            property_id=property_id,
            booking_id=booking_id,
            payment_id=payment_id,
            refund_id=refund_id,
            event_type=event_type,
            idempotency_key=idempotency_key,
        )
        .on_conflict_do_nothing(constraint="uq_notification_outbox_idempotency")
    )
