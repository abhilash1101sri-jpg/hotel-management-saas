from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.models import AuditLog, Company, Tenant
from hotel_management.db.tenant import PlatformAdminAccessContext


@dataclass(frozen=True)
class PlatformCompany:
    tenant_id: UUID
    tenant_slug: str
    tenant_status: str
    company_id: UUID
    legal_name: str
    display_name: str
    company_status: str
    created_at: datetime


@dataclass(frozen=True)
class PlatformCompanyPage:
    items: list[PlatformCompany]
    total: int


class PlatformCompanyRepository:
    def __init__(self, session: AsyncSession, context: PlatformAdminAccessContext) -> None:
        self._session = session
        self._context = context

    def _base_query(self):
        return select(
            Tenant.id.label("tenant_id"),
            Tenant.slug.label("tenant_slug"),
            Tenant.status.label("tenant_status"),
            Company.id.label("company_id"),
            Company.legal_name,
            Company.display_name,
            Company.status.label("company_status"),
            Tenant.created_at,
        ).join(Company, Company.tenant_id == Tenant.id)

    @staticmethod
    def _to_company(row) -> PlatformCompany:
        return PlatformCompany(
            tenant_id=row.tenant_id,
            tenant_slug=row.tenant_slug,
            tenant_status=row.tenant_status,
            company_id=row.company_id,
            legal_name=row.legal_name,
            display_name=row.display_name,
            company_status=row.company_status,
            created_at=row.created_at,
        )

    async def list_companies(
        self,
        *,
        offset: int,
        limit: int,
        status_filter: str | None,
        search: str | None,
    ) -> PlatformCompanyPage:
        conditions = []
        if status_filter is not None:
            conditions.append(Tenant.status == status_filter)
        if search:
            pattern = f"%{search}%"
            conditions.append(
                or_(
                    Tenant.slug.ilike(pattern),
                    Company.display_name.ilike(pattern),
                    Company.legal_name.ilike(pattern),
                )
            )

        count_statement = (
            select(func.count(Tenant.id))
            .select_from(Tenant)
            .join(Company, Company.tenant_id == Tenant.id)
            .where(*conditions)
        )
        total = await self._session.scalar(count_statement)
        rows = await self._session.execute(
            self._base_query()
            .where(*conditions)
            .order_by(Tenant.created_at.desc(), Tenant.slug)
            .offset(offset)
            .limit(limit)
        )
        return PlatformCompanyPage(
            items=[self._to_company(row) for row in rows],
            total=total or 0,
        )

    async def get_company(self, tenant_id: UUID) -> PlatformCompany | None:
        row = (
            await self._session.execute(self._base_query().where(Tenant.id == tenant_id))
        ).one_or_none()
        return self._to_company(row) if row is not None else None

    async def set_status(
        self,
        *,
        tenant_id: UUID,
        status: str,
        actor_user_id: UUID,
        reason: str,
        request_id: str | None,
    ) -> PlatformCompany | None:
        company = await self.get_company(tenant_id)
        if company is None:
            return None
        if company.tenant_status == "closed":
            raise CompanyClosed

        tenant = await self._session.get(Tenant, tenant_id)
        db_company = await self._session.get(Company, company.company_id)
        if tenant is None or db_company is None:
            return None

        tenant.status = status
        tenant.updated_by_user_id = actor_user_id
        db_company.status = "active" if status == "active" else "disabled"
        db_company.updated_by_user_id = actor_user_id
        await self._session.flush()

        await self._session.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(tenant_id)},
        )
        self._session.add(
            AuditLog(
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                action="company.status_changed",
                entity_type="company",
                entity_id=company.company_id,
                request_id=request_id,
                reason=reason,
                details={
                    "tenant_status": status,
                    "company_status": db_company.status,
                    "previous_tenant_status": company.tenant_status,
                },
                created_by_user_id=actor_user_id,
                updated_by_user_id=actor_user_id,
            )
        )
        await self._session.flush()
        return await self.get_company(tenant_id)


class CompanyClosed(Exception):
    pass
