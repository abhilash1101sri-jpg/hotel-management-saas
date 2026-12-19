from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.auth import _require_csrf, _settings, _validate_origin
from hotel_management.api.dependencies import get_authenticated_user_id
from hotel_management.api.super_admin_subscription_schemas import (
    SubscriptionPlanCreateRequest,
    SubscriptionPlanListResponse,
    SubscriptionPlanResponse,
    SubscriptionPlanStatusRequest,
)
from hotel_management.db.platform_plan_repositories import PlatformSubscriptionPlan
from hotel_management.db.session import get_db_session
from hotel_management.db.tenant import PlatformAdminRequired
from hotel_management.services.platform_subscription_plans import (
    SubscriptionPlanNotFound,
    create_platform_subscription_plan_version,
    list_platform_subscription_plans,
    set_platform_subscription_plan_active,
)

router = APIRouter(
    prefix="/api/v1/super-admin/subscription-plans",
    tags=["super admin subscriptions"],
)


def _plan_response(plan: PlatformSubscriptionPlan) -> SubscriptionPlanResponse:
    return SubscriptionPlanResponse(
        id=plan.id,
        code=plan.code,
        version=plan.version,
        name=plan.name,
        currency=plan.currency,
        price=plan.price,
        billing_interval=plan.billing_interval,
        feature_limits=plan.feature_limits,
        is_active=plan.is_active,
        created_at=plan.created_at,
    )


@router.get("", response_model=SubscriptionPlanListResponse)
async def subscription_plan_list(
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    active_only: Annotated[bool | None, Query(alias="active")] = None,
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> SubscriptionPlanListResponse:
    try:
        page = await list_platform_subscription_plans(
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
    return SubscriptionPlanListResponse(
        items=[_plan_response(plan) for plan in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=SubscriptionPlanResponse, status_code=status.HTTP_201_CREATED)
async def create_subscription_plan_version(
    payload: SubscriptionPlanCreateRequest,
    request: Request,
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    reason: Annotated[
        str, Header(alias="X-Admin-Access-Reason", min_length=8, max_length=500)
    ],
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> SubscriptionPlanResponse:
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
        plan = await create_platform_subscription_plan_version(
            session,
            user_id=user_id,
            request_id=request_id,
            code=payload.code,
            name=payload.name,
            currency=payload.currency,
            price=payload.price,
            billing_interval=payload.billing_interval,
            feature_limits=payload.feature_limits,
            reason=reason,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    return _plan_response(plan)


@router.patch("/{plan_id}/status", response_model=SubscriptionPlanResponse)
async def subscription_plan_status(
    plan_id: UUID,
    payload: SubscriptionPlanStatusRequest,
    request: Request,
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    reason: Annotated[
        str, Header(alias="X-Admin-Access-Reason", min_length=8, max_length=500)
    ],
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> SubscriptionPlanResponse:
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
        plan = await set_platform_subscription_plan_active(
            session,
            user_id=user_id,
            request_id=request_id,
            plan_id=plan_id,
            is_active=payload.is_active,
            reason=reason,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    except SubscriptionPlanNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription plan not found.",
        ) from exc
    return _plan_response(plan)
