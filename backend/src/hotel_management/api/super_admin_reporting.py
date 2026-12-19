from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.dependencies import get_authenticated_user_id
from hotel_management.api.super_admin_reporting_schemas import (
    PlatformAuditEventListResponse,
    PlatformAuditEventResponse,
    PlatformCountResponse,
    PlatformReportResponse,
    TenantUsageListResponse,
    TenantUsageResponse,
)
from hotel_management.db.platform_reporting_repositories import (
    PlatformAuditEvent,
    PlatformCount,
    PlatformReport,
    TenantUsage,
)
from hotel_management.db.session import get_db_session
from hotel_management.db.tenant import PlatformAdminRequired
from hotel_management.services.platform_reporting import (
    get_platform_report,
    list_platform_audit_events,
    list_platform_tenant_usage,
)

router = APIRouter(prefix="/api/v1/super-admin", tags=["super admin reporting"])


@router.get("/usage", response_model=TenantUsageListResponse)
async def tenant_usage(
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    tenant_status: Annotated[
        str | None, Query(alias="status", pattern="^(active|suspended|closed)$")
    ] = None,
    search: Annotated[str | None, Query(max_length=63)] = None,
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> TenantUsageListResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        page = await list_platform_tenant_usage(
            session,
            user_id=user_id,
            request_id=request_id,
            offset=offset,
            limit=limit,
            status=tenant_status,
            search=search.strip() if search and search.strip() else None,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    return TenantUsageListResponse(
        items=[_tenant_usage_response(item) for item in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.get("/reports/overview", response_model=PlatformReportResponse)
async def platform_overview_report(
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    start_date: Annotated[date | None, Query(alias="startDate")] = None,
    end_date: Annotated[date | None, Query(alias="endDate")] = None,
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> PlatformReportResponse:
    if start_date is not None and end_date is not None and end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="endDate must be on or after startDate.",
        )
    response.headers["Cache-Control"] = "no-store"
    try:
        report = await get_platform_report(
            session,
            user_id=user_id,
            request_id=request_id,
            start_date=start_date,
            end_date=end_date,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    return _platform_report_response(report)


@router.get("/audit-logs", response_model=PlatformAuditEventListResponse)
async def platform_audit_logs(
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    action: Annotated[str | None, Query(min_length=3, max_length=100)] = None,
    actor_user_id: Annotated[UUID | None, Query(alias="userId")] = None,
    start_at: Annotated[datetime | None, Query(alias="startAt")] = None,
    end_at: Annotated[datetime | None, Query(alias="endAt")] = None,
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> PlatformAuditEventListResponse:
    normalized_start_at = _to_utc(start_at)
    normalized_end_at = _to_utc(end_at)
    if (
        normalized_start_at is not None
        and normalized_end_at is not None
        and normalized_end_at < normalized_start_at
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="endAt must be on or after startAt.",
        )
    response.headers["Cache-Control"] = "no-store"
    try:
        page = await list_platform_audit_events(
            session,
            user_id=user_id,
            request_id=request_id,
            offset=offset,
            limit=limit,
            action=action,
            actor_user_id=actor_user_id,
            start_at=normalized_start_at,
            end_at=normalized_end_at,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    return PlatformAuditEventListResponse(
        items=[_audit_event_response(event) for event in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


def _tenant_usage_response(usage: TenantUsage) -> TenantUsageResponse:
    return TenantUsageResponse(
        tenant_id=usage.tenant_id,
        tenant_slug=usage.tenant_slug,
        tenant_status=usage.tenant_status,
        company_count=usage.company_count,
        property_count=usage.property_count,
        booking_count=usage.booking_count,
        active_subscription_count=usage.active_subscription_count,
    )


def _platform_report_response(report: PlatformReport) -> PlatformReportResponse:
    return PlatformReportResponse(
        tenant_count=report.tenant_count,
        active_tenant_count=report.active_tenant_count,
        company_count=report.company_count,
        active_company_count=report.active_company_count,
        suspended_company_count=report.suspended_company_count,
        property_count=report.property_count,
        room_count=report.room_count,
        guest_count=report.guest_count,
        booking_count=report.booking_count,
        subscription_count=report.subscription_count,
        bookings_by_status=[_count_response(item) for item in report.bookings_by_status],
        subscriptions_by_status=[_count_response(item) for item in report.subscriptions_by_status],
    )


def _count_response(item: PlatformCount) -> PlatformCountResponse:
    return PlatformCountResponse(key=item.key, count=item.count)


def _audit_event_response(event: PlatformAuditEvent) -> PlatformAuditEventResponse:
    return PlatformAuditEventResponse(
        id=event.id,
        user_id=event.user_id,
        action=event.action,
        request_id=event.request_id,
        details=event.details,
        occurred_at=event.occurred_at,
    )


def _to_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
