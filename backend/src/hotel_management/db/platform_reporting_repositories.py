from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.models import (
    Booking,
    Company,
    Guest,
    Property,
    Room,
    SecurityAuditLog,
    Subscription,
    Tenant,
)
from hotel_management.db.tenant import PlatformAdminAccessContext


@dataclass(frozen=True)
class TenantUsage:
    tenant_id: UUID
    tenant_slug: str
    tenant_status: str
    company_count: int
    property_count: int
    booking_count: int
    active_subscription_count: int


@dataclass(frozen=True)
class TenantUsagePage:
    items: list[TenantUsage]
    total: int


@dataclass(frozen=True)
class PlatformCount:
    key: str
    count: int


@dataclass(frozen=True)
class PlatformReport:
    tenant_count: int
    active_tenant_count: int
    company_count: int
    active_company_count: int
    suspended_company_count: int
    property_count: int
    room_count: int
    guest_count: int
    booking_count: int
    subscription_count: int
    bookings_by_status: list[PlatformCount]
    subscriptions_by_status: list[PlatformCount]


@dataclass(frozen=True)
class PlatformAuditEvent:
    id: UUID
    user_id: UUID | None
    action: str
    request_id: str | None
    details: dict[str, object]
    occurred_at: datetime


@dataclass(frozen=True)
class PlatformAuditEventPage:
    items: list[PlatformAuditEvent]
    total: int


class PlatformReportingRepository:
    def __init__(self, session: AsyncSession, context: PlatformAdminAccessContext) -> None:
        self._session = session
        self._context = context

    async def list_tenant_usage(
        self,
        *,
        offset: int,
        limit: int,
        status: str | None,
        search: str | None,
    ) -> TenantUsagePage:
        company_counts = (
            select(Company.tenant_id, func.count(Company.id).label("company_count"))
            .group_by(Company.tenant_id)
            .subquery()
        )
        property_counts = (
            select(Property.tenant_id, func.count(Property.id).label("property_count"))
            .group_by(Property.tenant_id)
            .subquery()
        )
        booking_counts = (
            select(Booking.tenant_id, func.count(Booking.id).label("booking_count"))
            .group_by(Booking.tenant_id)
            .subquery()
        )
        subscription_counts = (
            select(
                Subscription.tenant_id,
                func.count(Subscription.id).label("active_subscription_count"),
            )
            .where(Subscription.status.in_(("trialing", "active", "past_due")))
            .group_by(Subscription.tenant_id)
            .subquery()
        )
        conditions = []
        if status is not None:
            conditions.append(Tenant.status == status)
        if search:
            conditions.append(Tenant.slug.ilike(f"%{search}%"))
        total = await self._session.scalar(select(func.count(Tenant.id)).where(*conditions))
        statement = (
            select(
                Tenant.id,
                Tenant.slug,
                Tenant.status,
                func.coalesce(company_counts.c.company_count, 0).label("company_count"),
                func.coalesce(property_counts.c.property_count, 0).label("property_count"),
                func.coalesce(booking_counts.c.booking_count, 0).label("booking_count"),
                func.coalesce(subscription_counts.c.active_subscription_count, 0).label(
                    "active_subscription_count"
                ),
            )
            .outerjoin(company_counts, company_counts.c.tenant_id == Tenant.id)
            .outerjoin(property_counts, property_counts.c.tenant_id == Tenant.id)
            .outerjoin(booking_counts, booking_counts.c.tenant_id == Tenant.id)
            .outerjoin(subscription_counts, subscription_counts.c.tenant_id == Tenant.id)
            .where(*conditions)
            .order_by(Tenant.slug, Tenant.id)
            .offset(offset)
            .limit(limit)
        )
        rows = (await self._session.execute(statement)).all()
        return TenantUsagePage(
            items=[
                TenantUsage(
                    tenant_id=row.id,
                    tenant_slug=row.slug,
                    tenant_status=row.status,
                    company_count=row.company_count,
                    property_count=row.property_count,
                    booking_count=row.booking_count,
                    active_subscription_count=row.active_subscription_count,
                )
                for row in rows
            ],
            total=total or 0,
        )

    async def get_platform_report(
        self,
        *,
        start_date: date | None,
        end_date: date | None,
    ) -> PlatformReport:
        booking_conditions = []
        if start_date is not None:
            booking_conditions.append(Booking.check_in >= start_date)
        if end_date is not None:
            booking_conditions.append(Booking.check_in <= end_date)
        totals = (
            await self._session.execute(
                select(
                    select(func.count(Tenant.id)).scalar_subquery().label("tenant_count"),
                    select(func.count(Tenant.id))
                    .where(Tenant.status == "active")
                    .scalar_subquery()
                    .label("active_tenant_count"),
                    select(func.count(Company.id)).scalar_subquery().label("company_count"),
                    select(func.count(Company.id))
                    .join(Tenant, Tenant.id == Company.tenant_id)
                    .where(Company.status == "active", Tenant.status == "active")
                    .scalar_subquery()
                    .label("active_company_count"),
                    select(func.count(Company.id))
                    .join(Tenant, Tenant.id == Company.tenant_id)
                    .where(Tenant.status == "suspended")
                    .scalar_subquery()
                    .label("suspended_company_count"),
                    select(func.count(Property.id)).scalar_subquery().label("property_count"),
                    select(func.count(Room.id)).scalar_subquery().label("room_count"),
                    select(func.count(Guest.id)).scalar_subquery().label("guest_count"),
                    select(func.count(Booking.id))
                    .where(*booking_conditions)
                    .scalar_subquery()
                    .label("booking_count"),
                    select(func.count(Subscription.id))
                    .where(Subscription.status.in_(("trialing", "active", "past_due")))
                    .scalar_subquery()
                    .label("subscription_count"),
                )
            )
        ).one()
        booking_rows = (
            await self._session.execute(
                select(Booking.status, func.count(Booking.id))
                .where(*booking_conditions)
                .group_by(Booking.status)
                .order_by(Booking.status)
            )
        ).all()
        subscription_rows = (
            await self._session.execute(
                select(Subscription.status, func.count(Subscription.id))
                .group_by(Subscription.status)
                .order_by(Subscription.status)
            )
        ).all()
        return PlatformReport(
            tenant_count=totals.tenant_count,
            active_tenant_count=totals.active_tenant_count,
            company_count=totals.company_count,
            active_company_count=totals.active_company_count,
            suspended_company_count=totals.suspended_company_count,
            property_count=totals.property_count,
            room_count=totals.room_count,
            guest_count=totals.guest_count,
            booking_count=totals.booking_count,
            subscription_count=totals.subscription_count,
            bookings_by_status=[PlatformCount(key=row[0], count=row[1]) for row in booking_rows],
            subscriptions_by_status=[
                PlatformCount(key=row[0], count=row[1]) for row in subscription_rows
            ],
        )

    async def list_audit_events(
        self,
        *,
        offset: int,
        limit: int,
        action: str | None,
        user_id: UUID | None,
        start_at: datetime | None,
        end_at: datetime | None,
    ) -> PlatformAuditEventPage:
        conditions = []
        if action is not None:
            conditions.append(SecurityAuditLog.action == action)
        if user_id is not None:
            conditions.append(SecurityAuditLog.user_id == user_id)
        if start_at is not None:
            conditions.append(SecurityAuditLog.occurred_at >= start_at)
        if end_at is not None:
            conditions.append(SecurityAuditLog.occurred_at <= end_at)
        total = await self._session.scalar(
            select(func.count(SecurityAuditLog.id)).where(*conditions)
        )
        rows = await self._session.scalars(
            select(SecurityAuditLog)
            .where(*conditions)
            .order_by(SecurityAuditLog.occurred_at.desc(), SecurityAuditLog.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return PlatformAuditEventPage(
            items=[
                PlatformAuditEvent(
                    id=event.id,
                    user_id=event.user_id,
                    action=event.action,
                    request_id=event.request_id,
                    details=event.details,
                    occurred_at=event.occurred_at,
                )
                for event in rows
            ],
            total=total or 0,
        )
