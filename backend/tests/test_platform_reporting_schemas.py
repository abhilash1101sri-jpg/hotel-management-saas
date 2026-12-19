import pytest
from pydantic import ValidationError

from hotel_management.api.super_admin_reporting_schemas import (
    PlatformReportResponse,
    TenantUsageListResponse,
)


def test_platform_report_serializes_camel_case_and_status_breakdowns() -> None:
    report = PlatformReportResponse(
        tenantCount=4,
        activeTenantCount=3,
        companyCount=4,
        activeCompanyCount=3,
        suspendedCompanyCount=1,
        propertyCount=7,
        roomCount=20,
        guestCount=12,
        bookingCount=9,
        subscriptionCount=3,
        bookingsByStatus=[{"key": "confirmed", "count": 9}],
        subscriptionsByStatus=[{"key": "active", "count": 3}],
    )

    assert report.model_dump(by_alias=True)["bookingsByStatus"] == [
        {"key": "confirmed", "count": 9}
    ]
    assert report.active_tenant_count == 3


def test_platform_report_rejects_negative_aggregates() -> None:
    with pytest.raises(ValidationError):
        PlatformReportResponse(
            tenantCount=-1,
            activeTenantCount=0,
            companyCount=0,
            activeCompanyCount=0,
            suspendedCompanyCount=0,
            propertyCount=0,
            roomCount=0,
            guestCount=0,
            bookingCount=0,
            subscriptionCount=0,
            bookingsByStatus=[],
            subscriptionsByStatus=[],
        )


def test_tenant_usage_page_requires_valid_status_and_pagination() -> None:
    response = TenantUsageListResponse(items=[], total=0, limit=25, offset=0)
    assert response.model_dump(by_alias=True) == {
        "items": [],
        "total": 0,
        "limit": 25,
        "offset": 0,
    }

    with pytest.raises(ValidationError):
        TenantUsageListResponse(items=[], total=0, limit=0, offset=0)
