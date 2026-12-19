from datetime import date, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.platform_reporting_repositories import (
    PlatformAuditEventPage,
    PlatformReport,
    PlatformReportingRepository,
    TenantUsagePage,
)
from hotel_management.db.tenant import audited_platform_access_transaction


async def list_platform_tenant_usage(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    offset: int,
    limit: int,
    status: str | None,
    search: str | None,
) -> TenantUsagePage:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.tenant_usage_listed",
        request_id=request_id,
        details={"scope": "tenant_usage"},
    ) as context:
        return await PlatformReportingRepository(session, context).list_tenant_usage(
            offset=offset,
            limit=limit,
            status=status,
            search=search,
        )


async def get_platform_report(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    start_date: date | None,
    end_date: date | None,
) -> PlatformReport:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.report_viewed",
        request_id=request_id,
        details={"scope": "platform_overview"},
    ) as context:
        return await PlatformReportingRepository(session, context).get_platform_report(
            start_date=start_date,
            end_date=end_date,
        )


async def list_platform_audit_events(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    offset: int,
    limit: int,
    action: str | None,
    actor_user_id: UUID | None,
    start_at: datetime | None,
    end_at: datetime | None,
) -> PlatformAuditEventPage:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.audit_logs_viewed",
        request_id=request_id,
        details={"scope": "security_audit_logs"},
    ) as context:
        return await PlatformReportingRepository(session, context).list_audit_events(
            offset=offset,
            limit=limit,
            action=action,
            user_id=actor_user_id,
            start_at=start_at,
            end_at=end_at,
        )
