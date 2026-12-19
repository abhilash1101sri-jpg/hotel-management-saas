from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.platform_plan_repositories import (
    PlatformSubscriptionPlan,
    PlatformSubscriptionPlanPage,
    PlatformSubscriptionPlanRepository,
)
from hotel_management.db.tenant import audited_platform_access_transaction


class SubscriptionPlanNotFound(Exception):
    pass


async def list_platform_subscription_plans(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    offset: int,
    limit: int,
    active_only: bool | None,
) -> PlatformSubscriptionPlanPage:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.subscription_plans_listed",
        request_id=request_id,
        details={"scope": "subscription_plan_catalog"},
    ) as context:
        return await PlatformSubscriptionPlanRepository(session, context).list_plans(
            offset=offset,
            limit=limit,
            active_only=active_only,
        )


async def create_platform_subscription_plan_version(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    code: str,
    name: str,
    currency: str,
    price: Decimal,
    billing_interval: str,
    feature_limits: dict[str, int | bool],
    reason: str,
) -> PlatformSubscriptionPlan:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.subscription_plan_version_created",
        request_id=request_id,
        details={
            "code": code,
            "price": str(price),
            "reason": reason,
        },
    ) as context:
        return await PlatformSubscriptionPlanRepository(session, context).create_version(
            code=code,
            name=name,
            currency=currency,
            price=price,
            billing_interval=billing_interval,
            feature_limits=feature_limits,
        )


async def set_platform_subscription_plan_active(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    plan_id: UUID,
    is_active: bool,
    reason: str,
) -> PlatformSubscriptionPlan:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.subscription_plan_status_changed",
        request_id=request_id,
        details={"plan_id": str(plan_id), "is_active": str(is_active), "reason": reason},
    ) as context:
        plan = await PlatformSubscriptionPlanRepository(session, context).set_active(
            plan_id=plan_id,
            is_active=is_active,
        )
        if plan is None:
            raise SubscriptionPlanNotFound
        return plan
