from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.models import SubscriptionPlan
from hotel_management.db.tenant import PlatformAdminAccessContext


@dataclass(frozen=True)
class PlatformSubscriptionPlan:
    id: UUID
    code: str
    version: int
    name: str
    currency: str
    price: Decimal
    billing_interval: str
    feature_limits: dict[str, int | bool]
    is_active: bool
    created_at: datetime


@dataclass(frozen=True)
class PlatformSubscriptionPlanPage:
    items: list[PlatformSubscriptionPlan]
    total: int


def _to_plan(plan: SubscriptionPlan) -> PlatformSubscriptionPlan:
    return PlatformSubscriptionPlan(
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


class PlatformSubscriptionPlanRepository:
    def __init__(self, session: AsyncSession, context: PlatformAdminAccessContext) -> None:
        self._session = session
        self._context = context

    async def list_plans(
        self,
        *,
        offset: int,
        limit: int,
        active_only: bool | None,
    ) -> PlatformSubscriptionPlanPage:
        conditions = []
        if active_only is not None:
            conditions.append(SubscriptionPlan.is_active.is_(active_only))
        total = await self._session.scalar(
            select(func.count(SubscriptionPlan.id)).where(*conditions)
        )
        plans = await self._session.scalars(
            select(SubscriptionPlan)
            .where(*conditions)
            .order_by(SubscriptionPlan.code, SubscriptionPlan.version.desc())
            .offset(offset)
            .limit(limit)
        )
        return PlatformSubscriptionPlanPage(
            items=[_to_plan(plan) for plan in plans],
            total=total or 0,
        )

    async def create_version(
        self,
        *,
        code: str,
        name: str,
        currency: str,
        price: Decimal,
        billing_interval: str,
        feature_limits: dict[str, int | bool],
    ) -> PlatformSubscriptionPlan:
        await self._lock_code(code)
        latest_version = await self._session.scalar(
            select(func.max(SubscriptionPlan.version)).where(SubscriptionPlan.code == code)
        )
        await self._session.execute(
            update(SubscriptionPlan)
            .where(SubscriptionPlan.code == code, SubscriptionPlan.is_active.is_(True))
            .values(is_active=False)
        )
        plan = SubscriptionPlan(
            code=code,
            version=(latest_version or 0) + 1,
            name=name,
            currency=currency,
            price=price,
            billing_interval=billing_interval,
            feature_limits=feature_limits,
            is_active=True,
        )
        self._session.add(plan)
        await self._session.flush()
        return _to_plan(plan)

    async def set_active(
        self, *, plan_id: UUID, is_active: bool
    ) -> PlatformSubscriptionPlan | None:
        plan = await self._session.get(SubscriptionPlan, plan_id)
        if plan is None:
            return None
        await self._lock_code(plan.code)
        if is_active:
            await self._session.execute(
                update(SubscriptionPlan)
                .where(
                    SubscriptionPlan.code == plan.code,
                    SubscriptionPlan.id != plan_id,
                    SubscriptionPlan.is_active.is_(True),
                )
                .values(is_active=False)
            )
        plan.is_active = is_active
        await self._session.flush()
        return _to_plan(plan)

    async def _lock_code(self, code: str) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:code, 0))"),
            {"code": code},
        )
