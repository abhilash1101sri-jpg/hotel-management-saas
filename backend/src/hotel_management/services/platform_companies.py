from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.platform_company_repositories import (
    CompanyClosed,
    PlatformCompany,
    PlatformCompanyPage,
    PlatformCompanyRepository,
)
from hotel_management.db.tenant import audited_platform_access_transaction


class PlatformCompanyNotFound(Exception):
    pass


class ClosedCompanyCannotBeReactivated(Exception):
    pass


async def list_platform_companies(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
    offset: int,
    limit: int,
    status_filter: str | None,
    search: str | None,
) -> PlatformCompanyPage:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.companies_listed",
        request_id=request_id,
        details={"scope": "company_list"},
    ) as context:
        return await PlatformCompanyRepository(session, context).list_companies(
            offset=offset,
            limit=limit,
            status_filter=status_filter,
            search=search,
        )


async def get_platform_company(
    session: AsyncSession,
    *,
    user_id: UUID,
    tenant_id: UUID,
    request_id: str | None,
) -> PlatformCompany:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.company_viewed",
        request_id=request_id,
        details={"tenant_id": str(tenant_id)},
    ) as context:
        company = await PlatformCompanyRepository(session, context).get_company(tenant_id)
        if company is None:
            raise PlatformCompanyNotFound
        return company


async def set_platform_company_status(
    session: AsyncSession,
    *,
    user_id: UUID,
    tenant_id: UUID,
    status: str,
    reason: str,
    request_id: str | None,
) -> PlatformCompany:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.company_status_changed",
        request_id=request_id,
        details={
            "tenant_id": str(tenant_id),
            "requested_status": status,
            "reason": reason,
        },
    ) as context:
        repository = PlatformCompanyRepository(session, context)
        try:
            company = await repository.set_status(
                tenant_id=tenant_id,
                status=status,
                actor_user_id=user_id,
                reason=reason,
                request_id=request_id,
            )
        except CompanyClosed as exc:
            raise ClosedCompanyCannotBeReactivated from exc
        if company is None:
            raise PlatformCompanyNotFound
        return company
