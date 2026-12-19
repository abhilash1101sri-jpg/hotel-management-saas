import hashlib
import json
from decimal import Decimal

from sqlalchemy import select

from hotel_management.db.financial_ledger import post_ledger_entry
from hotel_management.db.models import Booking, BookingRoom
from hotel_management.db.tenant import TenantDatabase


async def post_confirmed_booking_charges(database: TenantDatabase, booking: Booking) -> None:
    rooms = await database.session.scalars(
        select(BookingRoom)
        .where(
            BookingRoom.tenant_id == database.context.tenant_id,
            BookingRoom.booking_id == booking.id,
        )
        .order_by(BookingRoom.line_number)
    )
    for room in rooms:
        tax_rate = Decimal(str(room.rate_snapshot.get("tax_rate", "0")))
        postings = (
            (
                "room_charge",
                "debit",
                room.room_amount,
                f"Room charges, booking line {room.line_number}",
            ),
            (
                "discount",
                "credit",
                room.discount_amount,
                f"Booking discount, booking line {room.line_number}",
            ),
            (
                "tax",
                "debit",
                room.tax_amount,
                f"Tax, booking line {room.line_number}",
            ),
        )
        for entry_type, side, amount, description in postings:
            if amount <= 0:
                continue
            fingerprint = hashlib.sha256(
                json.dumps(
                    {
                        "booking_id": str(booking.id),
                        "booking_room_id": str(room.id),
                        "type": entry_type,
                        "amount": str(amount),
                        "currency": room.currency,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
            await post_ledger_entry(
                database.session,
                database.context,
                property_id=booking.property_id,
                guest_id=booking.guest_id,
                booking_id=booking.id,
                booking_room_id=room.id,
                entry_type=entry_type,
                side=side,
                amount=amount,
                currency=room.currency,
                tax_rate_snapshot=tax_rate if entry_type == "tax" else None,
                description=description,
                idempotency_key=f"booking-room:{room.id}:{entry_type}",
                idempotency_fingerprint=fingerprint,
                system_generated=database.context.user_id.int == 0,
            )
