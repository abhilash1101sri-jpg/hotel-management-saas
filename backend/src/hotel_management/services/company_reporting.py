from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.company_reporting_repositories import (
    COMPANY_REPORT_TYPES,
    CompanyReportingRepository,
    CompanyReportPage,
)
from hotel_management.db.tenant import TenantContext

FINANCIAL_REPORTS = {"revenue", "guest_balances", "expenses", "payments"}
FRONT_DESK_REPORTS = {"arrivals", "departures"}


class CompanyReportNotFound(Exception):
    pass


class CompanyReportPermissionRequired(Exception):
    pass


def permissions_for_report(report_type: str) -> tuple[str, ...]:
    if report_type in FINANCIAL_REPORTS:
        return ("finance.read",)
    if report_type in FRONT_DESK_REPORTS:
        return ("frontdesk.read", "frontdesk.manage")
    return ("bookings.read",)


async def run_company_report(
    session: AsyncSession,
    context: TenantContext,
    *,
    report_type: str,
    property_id: UUID | None,
    from_date: date,
    through_date: date,
    limit: int,
    offset: int,
) -> CompanyReportPage:
    if report_type not in COMPANY_REPORT_TYPES:
        raise ValueError("Unsupported report type.")
    if through_date < from_date:
        raise ValueError("through_date must not precede from_date.")
    if (through_date - from_date).days > 365:
        raise ValueError("Report date range cannot exceed 366 days.")
    if report_type != "property_comparison" and property_id is None:
        raise ValueError("A property is required for this report.")
    try:
        return await CompanyReportingRepository(session, context).run(
            report_type=report_type,
            property_id=property_id,
            from_date=from_date,
            through_date=through_date,
            limit=limit,
            offset=offset,
        )
    except LookupError as exc:
        raise CompanyReportNotFound from exc
