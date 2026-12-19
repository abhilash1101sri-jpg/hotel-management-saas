from datetime import date

import pytest
from pydantic import ValidationError

from hotel_management.api.company_reporting_schemas import (
    CompanyReportResponse,
    ReportExportRequest,
)
from hotel_management.services.company_reporting import (
    FINANCIAL_REPORTS,
    FRONT_DESK_REPORTS,
    permissions_for_report,
)


def test_company_report_response_serializes_pagination_contract() -> None:
    report = CompanyReportResponse(
        reportType="bookings_daily",
        items=[{"booking_count": 2}],
        total=2,
        limit=25,
        offset=0,
        fromDate=date(2026, 1, 1),
        throughDate=date(2026, 1, 2),
    )

    assert report.model_dump(by_alias=True)["fromDate"] == date(2026, 1, 1)
    assert report.model_dump(by_alias=True)["items"] == [{"booking_count": 2}]


def test_export_request_rejects_reversed_and_excessive_date_ranges() -> None:
    with pytest.raises(ValidationError):
        ReportExportRequest(fromDate="2026-02-02", throughDate="2026-02-01")
    with pytest.raises(ValidationError):
        ReportExportRequest(fromDate="2025-01-01", throughDate="2026-01-02")


def test_report_permissions_keep_finance_and_front_desk_reports_scoped() -> None:
    assert all(permissions_for_report(item) == ("finance.read",) for item in FINANCIAL_REPORTS)
    assert all(
        permissions_for_report(item) == ("frontdesk.read", "frontdesk.manage")
        for item in FRONT_DESK_REPORTS
    )
    assert permissions_for_report("occupancy") == ("bookings.read",)
