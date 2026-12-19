from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.models import Booking, Company, Property, Subscription, Tenant
from hotel_management.db.tenant import PlatformAdminAccessContext


@dataclass(frozen=True)
class PlatformDashboardStats:
    tenants_total: int
    tenants_active: int
    tenants_suspended: int
    companies_total: int
    companies_active: int
    properties_total: int
    bookings_total: int
    subscriptions_active: int


class PlatformDashboardRepository:
    def __init__(self, session: AsyncSession, context: PlatformAdminAccessContext) -> None:
        self._session = session
        self._context = context

    async def get_stats(self) -> PlatformDashboardStats:
        statement = select(
            select(func.count(Tenant.id)).scalar_subquery().label("tenants_total"),
            select(func.count(Tenant.id))
            .where(Tenant.status == "active")
            .scalar_subquery()
            .label("tenants_active"),
            select(func.count(Tenant.id))
            .where(Tenant.status == "suspended")
            .scalar_subquery()
            .label("tenants_suspended"),
            select(func.count(Company.id)).scalar_subquery().label("companies_total"),
            select(func.count(Company.id))
            .where(Company.status == "active")
            .scalar_subquery()
            .label("companies_active"),
            select(func.count(Property.id)).scalar_subquery().label("properties_total"),
            select(func.count(Booking.id)).scalar_subquery().label("bookings_total"),
            select(func.count(Subscription.id))
            .where(Subscription.status.in_(("trialing", "active", "past_due")))
            .scalar_subquery()
            .label("subscriptions_active"),
        )
        row = (await self._session.execute(statement)).one()
        return PlatformDashboardStats(
            tenants_total=row.tenants_total,
            tenants_active=row.tenants_active,
            tenants_suspended=row.tenants_suspended,
            companies_total=row.companies_total,
            companies_active=row.companies_active,
            properties_total=row.properties_total,
            bookings_total=row.bookings_total,
            subscriptions_active=row.subscriptions_active,
        )
