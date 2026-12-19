from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.auth import _require_csrf, _settings, _validate_origin
from hotel_management.api.dependencies import get_authenticated_user_id
from hotel_management.api.super_admin_template_schemas import (
    WebsiteTemplateCreateRequest,
    WebsiteTemplateListResponse,
    WebsiteTemplateResponse,
    WebsiteTemplateStatusRequest,
)
from hotel_management.db.platform_template_repositories import PlatformWebsiteTemplate
from hotel_management.db.session import get_db_session
from hotel_management.db.tenant import PlatformAdminRequired
from hotel_management.services.platform_website_templates import (
    WebsiteTemplateNotFound,
    create_platform_website_template_version,
    list_platform_website_templates,
    set_platform_website_template_active,
)

router = APIRouter(prefix="/api/v1/super-admin/website-templates", tags=["super admin templates"])


def _template_response(template: PlatformWebsiteTemplate) -> WebsiteTemplateResponse:
    return WebsiteTemplateResponse(
        id=template.id,
        code=template.code,
        version=template.version,
        name=template.name,
        template_schema=template.template_schema,
        is_active=template.is_active,
        created_at=template.created_at,
    )


@router.get("", response_model=WebsiteTemplateListResponse)
async def template_list(
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    active_only: Annotated[bool | None, Query(alias="active")] = None,
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> WebsiteTemplateListResponse:
    try:
        page = await list_platform_website_templates(
            session,
            user_id=user_id,
            request_id=request_id,
            offset=offset,
            limit=limit,
            active_only=active_only,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    return WebsiteTemplateListResponse(
        items=[_template_response(template) for template in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=WebsiteTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_template_version(
    payload: WebsiteTemplateCreateRequest,
    request: Request,
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    reason: Annotated[
        str, Header(alias="X-Admin-Access-Reason", min_length=8, max_length=500)
    ],
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> WebsiteTemplateResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    if not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="An access reason is required.",
        )
    response.headers["Cache-Control"] = "no-store"
    try:
        template = await create_platform_website_template_version(
            session,
            user_id=user_id,
            request_id=request_id,
            code=payload.code,
            name=payload.name,
            template_schema=payload.template_schema.model_dump(mode="json", by_alias=True),
            reason=reason,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    return _template_response(template)


@router.patch("/{template_id}/status", response_model=WebsiteTemplateResponse)
async def template_status(
    template_id: UUID,
    payload: WebsiteTemplateStatusRequest,
    request: Request,
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    reason: Annotated[
        str, Header(alias="X-Admin-Access-Reason", min_length=8, max_length=500)
    ],
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> WebsiteTemplateResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    if not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="An access reason is required.",
        )
    response.headers["Cache-Control"] = "no-store"
    try:
        template = await set_platform_website_template_active(
            session,
            user_id=user_id,
            request_id=request_id,
            template_id=template_id,
            is_active=payload.is_active,
            reason=reason,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    except WebsiteTemplateNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Website template not found.",
        ) from exc
    return _template_response(template)
