import asyncio
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from hotel_management.services.background_tasks import _booking_email, _csv_content, _csv_value
from hotel_management.services.notifications import enqueue_booking_notification


def test_notification_enqueue_uses_atomic_idempotency() -> None:
    statements = []
    session = SimpleNamespace(execute=lambda statement: None)

    async def execute(statement):
        statements.append(statement)

    session.execute = execute
    database = SimpleNamespace(
        session=session,
        context=SimpleNamespace(tenant_id=uuid4()),
    )
    booking = SimpleNamespace(id=uuid4(), property_id=uuid4())

    asyncio.run(enqueue_booking_notification(database, booking, "booking_confirmation"))

    assert len(statements) == 1
    compiled = str(statements[0].compile(dialect=postgresql.dialect()))
    assert "INSERT INTO notification_outbox" in compiled
    assert "ON CONFLICT ON CONSTRAINT uq_notification_outbox_idempotency DO NOTHING" in compiled


def test_csv_export_escapes_formula_values_without_changing_decimal_values() -> None:
    assert _csv_value("=HYPERLINK('x')").startswith("'=")
    assert _csv_value("-10.00") == "'-10.00"
    content = _csv_content([{"amount": -10.0, "name": "@guest"}]).decode("utf-8-sig")
    assert "'@guest" in content


def test_booking_notification_uses_specific_event_copy() -> None:
    booking = SimpleNamespace(
        booking_code="BK-101",
        check_in=__import__("datetime").date(2026, 12, 6),
        check_out=__import__("datetime").date(2026, 12, 8),
        total_amount="120.00",
        currency="USD",
    )

    subject, body = _booking_email("arrival_reminder", booking)

    assert subject == "Your hotel arrival is tomorrow"
    assert "BK-101" in body
