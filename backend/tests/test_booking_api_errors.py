from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from hotel_management.api.bookings import _booking_conflict, _raise_engine_error
from hotel_management.services.booking_engine import PaymentAmountInvalid


def test_duplicate_offline_payment_reference_returns_conflict() -> None:
    error = IntegrityError(
        "INSERT INTO payments",
        {},
        SimpleNamespace(
            diag=SimpleNamespace(constraint_name="uq_payments_provider_reference")
        ),
    )

    with pytest.raises(HTTPException) as raised:
        _booking_conflict(error)

    assert raised.value.status_code == 409
    assert "unique receipt/reference" in raised.value.detail


def test_excess_payment_error_includes_current_outstanding_balance() -> None:
    with pytest.raises(HTTPException) as raised:
        _raise_engine_error(PaymentAmountInvalid(Decimal("25.00"), "USD"))

    assert raised.value.status_code == 422
    assert raised.value.detail == (
        "Payment amount exceeds the outstanding booking balance of 25.00 USD."
    )
