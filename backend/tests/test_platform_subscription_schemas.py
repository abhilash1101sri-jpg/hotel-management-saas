from decimal import Decimal

import pytest
from pydantic import ValidationError

from hotel_management.api.super_admin_subscription_schemas import (
    SubscriptionPlanCreateRequest,
    SubscriptionPlanStatusRequest,
)


def test_subscription_plan_request_normalizes_catalog_values() -> None:
    request = SubscriptionPlanCreateRequest(
        code="  PREMIUM-HOTEL ",
        name=" Premium ",
        currency=" usd ",
        price="49.90",
        billingInterval="monthly",
        featureLimits={"properties": 5, "customDomain": True},
    )

    assert request.code == "premium-hotel"
    assert request.name == "Premium"
    assert request.currency == "USD"
    assert request.price == Decimal("49.90")
    assert request.feature_limits == {"properties": 5, "customDomain": True}


@pytest.mark.parametrize(
    "changes",
    [
        {"price": "-0.01"},
        {"price": "1.999"},
        {"code": "-bad"},
        {"currency": "US1"},
        {"featureLimits": {"rooms": -1}},
        {"featureLimits": {"": 3}},
    ],
)
def test_subscription_plan_request_rejects_invalid_values(changes: dict[str, object]) -> None:
    payload: dict[str, object] = {
        "code": "standard",
        "name": "Standard",
        "currency": "USD",
        "price": "25.00",
        "billingInterval": "monthly",
        "featureLimits": {"properties": 2},
    }
    payload.update(changes)

    with pytest.raises(ValidationError):
        SubscriptionPlanCreateRequest.model_validate(payload)


def test_subscription_plan_status_request_requires_boolean() -> None:
    assert SubscriptionPlanStatusRequest(isActive=False).is_active is False
    with pytest.raises(ValidationError):
        SubscriptionPlanStatusRequest(isActive="inactive")
