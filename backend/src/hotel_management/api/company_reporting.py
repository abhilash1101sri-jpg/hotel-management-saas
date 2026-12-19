from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from hotel_management.api.company_admin import _require_mutation
from hotel_management.api.company_reporting_schemas import (
    CompanyReportCapabilitiesResponse,
    CompanyReportResponse,
    ReportExportRequest,
    ReportJobResponse,
)
from hotel_management.api.dependencies import get_tenant_database
from hotel_management.core.config import Settings, get_settings
from hotel_management.db.company_reporting_repositories import COMPANY_REPORT_TYPES
from hotel_management.db.models import (
    Permission,
    Property,
    ReportJob,
    RolePermission,
    UserRole,
)
from hotel_management.db.tenant import TenantDatabase
from hotel_management.services.company_reporting import (
    CompanyReportNotFound,
    permissions_for_report,
    run_company_report,
)
from hotel_management.services.website_media_storage import (
    AzureBlobMediaStorage,
    BlobStorageNotConfigured,
)

router = APIRouter(prefix="/api/v1/company-admin/reports", tags=["company reporting"])


async def _has_permission(database: TenantDatabase, permissions: tuple[str, ...]) -> bool:
    permission_id = await database.session.scalar(
        select(Permission.id)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(
            UserRole,
            (UserRole.tenant_id == RolePermission.tenant_id)
            & (UserRole.role_id == RolePermission.role_id),
        )
        .where(
            Permission.code.in_(permissions),
            RolePermission.tenant_id == database.context.tenant_id,
            UserRole.user_id == database.context.user_id,
        )
        .limit(1)
    )
    return permission_id is not None


async def _require_report_permission(database: TenantDatabase, report_type: str) -> None:
    if report_type not in COMPANY_REPORT_TYPES:
        raise HTTPException(status_code=404, detail="Report not found.")
    if not await _has_permission(database, permissions_for_report(report_type)):
        raise HTTPException(
            status_code=403,
            detail="The required report permission is not assigned.",
        )


@router.get("/capabilities", response_model=CompanyReportCapabilitiesResponse)
async def company_report_capabilities(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
) -> CompanyReportCapabilitiesResponse:
    available = [
        report_type
        for report_type in COMPANY_REPORT_TYPES
        if await _has_permission(database, permissions_for_report(report_type))
    ]
    return CompanyReportCapabilitiesResponse(report_types=available)


@router.get("/{report_type}", response_model=CompanyReportResponse)
async def company_report(
    report_type: str,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    from_date: Annotated[date, Query(alias="fromDate")],
    through_date: Annotated[date, Query(alias="throughDate")],
    property_id: Annotated[UUID | None, Query(alias="propertyId")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CompanyReportResponse:
    await _require_report_permission(database, report_type)
    if through_date < from_date:
        raise HTTPException(status_code=422, detail="throughDate must not precede fromDate.")
    if (through_date - from_date).days > 365:
        raise HTTPException(status_code=422, detail="Report date range cannot exceed 366 days.")
    try:
        report = await run_company_report(
            database.session,
            database.context,
            report_type=report_type,
            property_id=property_id,
            from_date=from_date,
            through_date=through_date,
            limit=limit,
            offset=offset,
        )
    except CompanyReportNotFound as exc:
        raise HTTPException(status_code=404, detail="Property not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return CompanyReportResponse(
        report_type=report.report_type,
        items=report.items,
        total=report.total,
        limit=report.limit,
        offset=report.offset,
        from_date=report.from_date,
        through_date=report.through_date,
    )


@router.post(
    "/{report_type}/exports",
    response_model=ReportJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_report_export(
    report_type: str,
    payload: ReportExportRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
) -> ReportJobResponse:
    _require_mutation(request)
    await _require_report_permission(database, report_type)
    if report_type != "property_comparison" and payload.property_id is None:
        raise HTTPException(status_code=422, detail="A property is required for this report.")
    if payload.property_id is not None:
        property_exists = await database.session.scalar(
            select(Property.id).where(
                Property.tenant_id == database.context.tenant_id,
                Property.id == payload.property_id,
            )
        )
        if property_exists is None:
            raise HTTPException(status_code=404, detail="Property not found.")
    pending_count = await database.session.scalar(
        select(func.count(ReportJob.id)).where(
            ReportJob.tenant_id == database.context.tenant_id,
            ReportJob.status.in_(("queued", "processing")),
        )
    )
    if (pending_count or 0) >= 5:
        raise HTTPException(
            status_code=429,
            detail="This company already has five report exports in progress.",
        )
    job = ReportJob(
        tenant_id=database.context.tenant_id,
        requester_user_id=database.context.user_id,
        created_by_user_id=database.context.user_id,
        report_type=report_type,
        parameters={
            "property_id": str(payload.property_id) if payload.property_id else None,
            "from_date": payload.from_date.isoformat(),
            "through_date": payload.through_date.isoformat(),
        },
    )
    database.session.add(job)
    try:
        await database.session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="The report export could not be queued.",
        ) from exc
    return ReportJobResponse(
        id=job.id,
        report_type=job.report_type,
        status=job.status,
        created_at=job.created_at,
        expires_at=job.expires_at,
    )


@router.get("/exports/{job_id}", response_model=ReportJobResponse)
async def get_report_export(
    job_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
) -> ReportJobResponse:
    job = await database.session.scalar(
        select(ReportJob).where(
            ReportJob.tenant_id == database.context.tenant_id,
            ReportJob.id == job_id,
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Report export not found.")
    await _require_report_permission(database, job.report_type)
    return ReportJobResponse(
        id=job.id,
        report_type=job.report_type,
        status=job.status,
        created_at=job.created_at,
        expires_at=job.expires_at,
        error_message=job.error_message,
    )


@router.get("/exports/{job_id}/download")
async def download_report_export(
    job_id: UUID,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
) -> Response:
    job = await database.session.scalar(
        select(ReportJob).where(
            ReportJob.tenant_id == database.context.tenant_id,
            ReportJob.id == job_id,
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Report export not found.")
    await _require_report_permission(database, job.report_type)
    if job.status != "completed" or not job.blob_key:
        raise HTTPException(status_code=409, detail="Report export is not ready.")
    if job.expires_at is None or job.expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=410, detail="Report export has expired.")
    settings = getattr(request.app.state, "settings", None)
    settings = settings if isinstance(settings, Settings) else get_settings()
    try:
        content = await AzureBlobMediaStorage(
            settings, container=settings.azure_report_container
        ).download(job.blob_key)
    except BlobStorageNotConfigured as exc:
        raise HTTPException(status_code=503, detail="Report storage is not configured.") from exc
    return Response(
        content=content,
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="report-{job.id}.csv"',
        },
    )
