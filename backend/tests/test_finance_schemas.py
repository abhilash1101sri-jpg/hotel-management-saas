import asyncio
import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from hotel_management.api.finance import receive_payment_webhook
from hotel_management.api.finance_schemas import FinanceGuestOption, PaymentWebhookPayload
from hotel_management.core.config import Settings
from hotel_management.db.models import Guest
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
