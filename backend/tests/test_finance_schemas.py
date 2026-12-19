import asyncio
import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from hotel_management.api.finance import receive_payment_webhook
from hotel_management.api.finance_schemas import FinanceGuestOption, PaymentWebhookPayload
from hotel_management.core.config import Settings
from hotel_management.db.models import Guest, GuestLedgerEntry
from hotel_management.db.tenant import TenantContext, TenantDatabase
from hotel_management.services.finance import FinanceService


def test_webhook_payload_normalizes_currency_and_keeps_decimal_amount() -> None:
    payload = PaymentWebhookPayload.model_validate(
        {
            "tenant_id": str(uuid4()),
            "provider": "gateway",
            "event_id": "event-1",
            "event_type": "payment.succeeded",
            "provider_reference": "payment-1",
            "amount": "10.10",
            "currency": "usd",
        }
    )

    assert payload.amount == Decimal("10.10")
    assert isinstance(payload.amount, Decimal)
    assert payload.currency == "USD"


def test_finance_guest_response_reads_normalized_email_from_guest_model() -> None:
    guest = Guest(
        id=uuid4(),
        tenant_id=uuid4(),
        first_name="Ari",
        last_name="Example",
        normalized_email="ari@example.com",
    )

    response = FinanceGuestOption.model_validate(guest)

    assert response.email == "ari@example.com"


def test_finance_guests_unions_guest_ids_from_all_financial_sources() -> None:
    property_id = uuid4()
    tenant_id = uuid4()
    guest = Guest(
        id=uuid4(),
        tenant_id=tenant_id,
        first_name="Ari",
        last_name="Example",
        normalized_email="ari@example.com",
    )
    session = SimpleNamespace(
        scalar=AsyncMock(return_value=property_id),
        scalars=AsyncMock(return_value=[guest]),
    )
    database = TenantDatabase(
        session=session,
        context=TenantContext(
            user_id=uuid4(),
            tenant_id=tenant_id,
            company_id=uuid4(),
        ),
    )

    guests = asyncio.run(FinanceService(database).guests(property_id))

    assert guests == [guest]
    query = session.scalars.await_args.args[0]
    assert "UNION" in str(query.compile()).upper()


def test_reverse_ledger_entry_reads_immutable_posting_without_update_lock() -> None:
    tenant_id = uuid4()
    entry_id = uuid4()
    original = SimpleNamespace(
        id=entry_id,
        tenant_id=tenant_id,
        entry_type="room_charge",
        side="debit",
        property_id=uuid4(),
        guest_id=uuid4(),
        booking_id=None,
        amount=Decimal("125.00"),
        currency="USD",
    )
    session = SimpleNamespace(
        scalar=AsyncMock(side_effect=[original, None]),
        execute=AsyncMock(),
        add=Mock(),
        flush=AsyncMock(),
    )
    database = TenantDatabase(
        session=session,
        context=TenantContext(
            user_id=uuid4(),
            tenant_id=tenant_id,
            company_id=uuid4(),
        ),
    )

    reversal = asyncio.run(
        FinanceService(database).reverse_ledger_entry(entry_id, "Correcting a posting")
    )

    original_query = session.scalar.await_args_list[0].args[0]
    assert "FOR UPDATE" not in str(original_query.compile()).upper()
    assert isinstance(reversal, GuestLedgerEntry)
    assert reversal.reversal_of_entry_id == entry_id
    assert "pg_advisory_xact_lock" in str(session.execute.await_args.args[0])


def test_add_discount_reads_immutable_postings_without_update_lock() -> None:
    tenant_id = uuid4()
    property_id = uuid4()
    guest_id = uuid4()
    property_record = SimpleNamespace(currency="USD", tax_rate=Decimal("0"))
    prior_entry = SimpleNamespace(
        entry_type="service_charge",
        amount=Decimal("100.00"),
        side="debit",
    )
    session = SimpleNamespace(
        scalar=AsyncMock(side_effect=[None, property_record, guest_id, None]),
        scalars=AsyncMock(return_value=[prior_entry]),
        execute=AsyncMock(),
        add=Mock(),
        flush=AsyncMock(),
    )
    database = TenantDatabase(
        session=session,
        context=TenantContext(
            user_id=uuid4(),
            tenant_id=tenant_id,
            company_id=uuid4(),
        ),
    )

    entries = asyncio.run(
        FinanceService(database).add_discount(
            property_id=property_id,
            guest_id=guest_id,
            booking_id=None,
            amount=Decimal("20.00"),
            currency="USD",
            reason="Guest service recovery",
            idempotency_key="discount-1",
        )
    )

    prior_entries_query = session.scalars.await_args.args[0]
    assert "FOR UPDATE" not in str(prior_entries_query.compile()).upper()
    assert len(entries) == 1
    assert "pg_advisory_xact_lock" in str(session.execute.await_args.args[0])


def test_create_invoice_reads_immutable_postings_without_update_lock() -> None:
    tenant_id = uuid4()
    property_id = uuid4()
    guest_id = uuid4()
    property_record = SimpleNamespace(currency="USD", tax_rate=Decimal("0"))
    prior_entry = SimpleNamespace(
        id=uuid4(),
        entry_type="service_charge",
        side="debit",
        amount=Decimal("100.00"),
        guest_charge_id=None,
        description="Room service",
    )
    session = SimpleNamespace(
        scalar=AsyncMock(side_effect=[property_record, guest_id]),
        scalars=AsyncMock(side_effect=[[prior_entry], []]),
        add=Mock(),
        flush=AsyncMock(),
    )
    database = TenantDatabase(
        session=session,
        context=TenantContext(
            user_id=uuid4(),
            tenant_id=tenant_id,
            company_id=uuid4(),
        ),
    )

    invoice = asyncio.run(
        FinanceService(database).create_invoice(
            property_id=property_id,
            guest_id=guest_id,
            booking_id=None,
            currency="USD",
            due_at=None,
        )
    )

    ledger_query = session.scalars.await_args_list[0].args[0]
    payment_query = session.scalars.await_args_list[1].args[0]
    assert "FOR UPDATE" not in str(ledger_query.compile()).upper()
    assert "FOR UPDATE" in str(payment_query.compile()).upper()
    assert invoice.total == Decimal("100.00")


def test_webhook_rejects_invalid_signature_before_database_access() -> None:
    raw_body = json.dumps(
        {
            "tenant_id": str(uuid4()),
            "provider": "gateway",
            "event_id": "event-1",
            "event_type": "payment.succeeded",
            "provider_reference": "payment-1",
            "amount": "10.10",
            "currency": "USD",
        }
    ).encode()
    request = SimpleNamespace(
        body=AsyncMock(return_value=raw_body),
        app=SimpleNamespace(
            state=SimpleNamespace(settings=Settings(payment_webhook_secret="s" * 32))
        ),
    )
    session = SimpleNamespace(begin=AsyncMock())

    with pytest.raises(HTTPException) as error:
        asyncio.run(
            receive_payment_webhook(
                "gateway",
                request,
                session,
                "invalid-signature",
            )
        )

    assert error.value.status_code == 401
    session.begin.assert_not_awaited()
