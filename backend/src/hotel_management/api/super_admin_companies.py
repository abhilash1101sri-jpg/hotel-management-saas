from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.auth import _require_csrf, _settings, _validate_origin
from hotel_management.api.dependencies import get_authenticated_user_id
from hotel_management.api.super_admin_company_schemas import (
    CompanyStatusUpdateRequest,
    PlatformCompanyListResponse,
    PlatformCompanyResponse,
)
from hotel_management.db.session import get_db_session
from hotel_management.db.tenant import PlatformAdminRequired
from hotel_management.services.platform_companies import (
    ClosedCompanyCannotBeReactivated,
    PlatformCompany,
    PlatformCompanyNotFound,
    get_platform_company,
    list_platform_companies,
    set_platform_company_status,
)

router = APIRouter(prefix="/api/v1/super-admin/companies", tags=["super admin companies"])


def _company_response(company: PlatformCompany) -> PlatformCompanyResponse:
    return PlatformCompanyResponse(
        tenant_id=company.tenant_id,
        tenant_slug=company.tenant_slug,
        tenant_status=company.tenant_status,
        company_id=company.company_id,
        legal_name=company.legal_name,
        display_name=company.display_name,
        company_status=company.company_status,
        created_at=company.created_at,
    )


@router.get("", response_model=PlatformCompanyListResponse)
async def company_list(
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    status_filter: Annotated[
        Literal["active", "suspended", "closed"] | None, Query(alias="status")
    ] = None,
    search: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> PlatformCompanyListResponse:
    try:
        page = await list_platform_companies(
            session,
            user_id=user_id,
            request_id=request_id,
            offset=offset,
            limit=limit,
            status_filter=status_filter,
            search=search.strip() if search else None,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    return PlatformCompanyListResponse(
        items=[_company_response(item) for item in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.get("/{tenant_id}", response_model=PlatformCompanyResponse)
async def company_details(
    tenant_id: UUID,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> PlatformCompanyResponse:
    try:
        company = await get_platform_company(
            session,
            user_id=user_id,
            tenant_id=tenant_id,
            request_id=request_id,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    except PlatformCompanyNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        ) from exc
    return _company_response(company)


@router.patch("/{tenant_id}/status", response_model=PlatformCompanyResponse)
async def company_status(
    tenant_id: UUID,
    payload: CompanyStatusUpdateRequest,
    request: Request,
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    reason: Annotated[str, Header(alias="X-Admin-Access-Reason", min_length=8, max_length=500)],
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> PlatformCompanyResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    response.headers["Cache-Control"] = "no-store"
    if not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="An access reason is required.",
        )
    try:
        company = await set_platform_company_status(
            session,
            user_id=user_id,
            tenant_id=tenant_id,
            status=payload.status,
            reason=reason,
            request_id=request_id,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    except PlatformCompanyNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        ) from exc
    except ClosedCompanyCannotBeReactivated as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A closed tenant cannot be reactivated.",
        ) from exc
    return _company_response(company)
