import asyncio
from datetime import time
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from hotel_management.api.company_admin_schemas import (
    CompanyProfileUpdate,
    PropertyCreate,
    PropertyUpdate,
    RateCalendarUpdate,
    RoomTypeCreate,
    RoomUpdate,
)
from hotel_management.services.company_admin import (
    CompanyAdminService,
    InvalidPropertyTimezone,
    InvalidRoomTypeCapacity,
)


def test_company_profile_accepts_https_branding_and_normalizes_colors() -> None:
    payload = CompanyProfileUpdate(
        logoUrl="https://cdn.example.test/logo.png",
        brandPrimaryColor="#12aBcD",
        brandAccentColor="#000000",
    )

    assert payload.logo_url == "https://cdn.example.test/logo.png"
    assert payload.brand_primary_color == "#12ABCD"


@pytest.mark.parametrize("logo_url", ["http://cdn.example.test/logo.png", "javascript:alert(1)"])
def test_company_profile_rejects_non_https_brand_urls(logo_url: str) -> None:
    with pytest.raises(ValidationError):
        CompanyProfileUpdate(logoUrl=logo_url)


def test_property_request_normalizes_identity_and_includes_local_arrival_times() -> None:
    payload = PropertyCreate(
        slug="  North-Star ",
        name=" North Star Hotel ",
        timezone="America/Los_Angeles",
        currency="usd",
        checkInTime="16:00",
        checkOutTime="10:30",
    )

    assert payload.slug == "north-star"
    assert payload.name == "North Star Hotel"
    assert payload.currency == "USD"
    assert payload.check_in_time == time(16, 0)
    assert payload.check_out_time == time(10, 30)


def test_property_service_rejects_unknown_iana_timezone() -> None:
    with pytest.raises(InvalidPropertyTimezone):
        CompanyAdminService._validate_timezone("Not/A-Timezone")


def test_property_service_accepts_indian_iana_timezone() -> None:
    CompanyAdminService._validate_timezone("Asia/Kolkata")


def test_room_type_capacity_must_be_consistent() -> None:
    with pytest.raises(ValidationError):
        RoomTypeCreate(
            code="KING",
            name="King",
            baseOccupancy=3,
            maxOccupancy=2,
        )


def test_partial_updates_reject_null_for_required_fields() -> None:
    with pytest.raises(ValidationError):
        CompanyProfileUpdate(displayName=None)
    with pytest.raises(ValidationError):
        PropertyUpdate(status=None)
    with pytest.raises(ValidationError):
        RoomUpdate(operationalStatus=None)


def test_room_type_update_checks_capacity_against_existing_value() -> None:
    property_id = uuid4()
    room_type_id = uuid4()
    repository = SimpleNamespace(
        get_room_type=AsyncMock(
            return_value=SimpleNamespace(
                property_id=property_id,
                base_occupancy=2,
                max_occupancy=4,
            )
        ),
        update_room_type=AsyncMock(),
    )
    service = object.__new__(CompanyAdminService)
    service._repository = repository

    async def update() -> None:
        with pytest.raises(InvalidRoomTypeCapacity):
            await service.update_room_type(
                property_id,
                room_type_id,
                {"base_occupancy": 5},
            )

    asyncio.run(update())
    repository.update_room_type.assert_not_awaited()


def test_room_update_requires_payload_and_decimal_rates_reject_fractional_cents() -> None:
    with pytest.raises(ValidationError):
        RoomUpdate()
    with pytest.raises(ValidationError):
        RateCalendarUpdate(amount=Decimal("10.001"))
    assert RoomUpdate(roomTypeId=uuid4()).room_type_id is not None
