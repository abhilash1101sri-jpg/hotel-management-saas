from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.models import (
    AuditLog,
    Company,
    PlatformAdminGrant,
    SecurityAuditLog,
    Tenant,
    User,
    UserMembership,
)


class TenantMembershipRequired(Exception):
    pass


class PlatformAdminRequired(Exception):
    pass


class TenantNotFound(Exception):
    pass


@dataclass(frozen=True)
class TenantContext:
    user_id: UUID
    tenant_id: UUID
    company_id: UUID | None
    is_platform_admin: bool = False


@dataclass(frozen=True)
class PlatformAdminAccessContext:
    user_id: UUID
    audit_id: UUID


@dataclass(frozen=True)
class TenantDatabase:
    session: AsyncSession
    context: TenantContext


async def _set_local_identity(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


async def _set_local_tenant(session: AsyncSession, tenant_id: UUID) -> None:
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )


@asynccontextmanager
async def verified_tenant_transaction(
    session: AsyncSession,
    *,
    user_id: UUID,
    tenant_id: UUID,
) -> AsyncIterator[TenantContext]:
    async with session.begin():
        await _set_local_identity(session, user_id)
        user_status = await session.scalar(select(User.status).where(User.id == user_id))
        if user_status != "active":
            raise TenantMembershipRequired
        membership = await session.scalar(
            select(UserMembership).where(
                UserMembership.tenant_id == tenant_id,
                UserMembership.user_id == user_id,
                UserMembership.status == "active",
            )
        )
        if membership is None:
            raise TenantMembershipRequired

        await _set_local_tenant(session, tenant_id)
        tenant_status = await session.scalar(select(Tenant.status).where(Tenant.id == tenant_id))
        company_status = await session.scalar(
            select(Company.status).where(
                Company.tenant_id == tenant_id,
                Company.id == membership.company_id,
            )
        )
        if tenant_status != "active" or company_status != "active":
            raise TenantMembershipRequired
        yield TenantContext(
            user_id=user_id,
            tenant_id=tenant_id,
            company_id=membership.company_id,
        )


async def _require_platform_admin(session: AsyncSession, user_id: UUID) -> None:
    user_status = await session.scalar(select(User.status).where(User.id == user_id))
    if user_status != "active":
        raise PlatformAdminRequired
    grant = await session.scalar(
        select(PlatformAdminGrant).where(
            PlatformAdminGrant.user_id == user_id,
            PlatformAdminGrant.status == "active",
        )
    )
    if grant is None:
        raise PlatformAdminRequired


@asynccontextmanager
async def audited_platform_tenant_transaction(
    session: AsyncSession,
    *,
    user_id: UUID,
    tenant_id: UUID,
    reason: str,
    request_id: str | None,
) -> AsyncIterator[TenantContext]:
    if not reason.strip():
        raise ValueError("A non-empty reason is required for platform tenant access.")

    async with session.begin():
        await _set_local_identity(session, user_id)
        await _require_platform_admin(session, user_id)
        await _set_local_tenant(session, tenant_id)
        company_id = await session.scalar(select(Company.id).where(Company.tenant_id == tenant_id))
        if company_id is None:
            raise TenantNotFound
        session.add(
            AuditLog(
                tenant_id=tenant_id,
                actor_user_id=user_id,
                action="super_admin.tenant_access",
                entity_type="tenant",
                entity_id=tenant_id,
                request_id=request_id,
                reason=reason,
                details={"access": "platform_admin"},
            )
        )
        await session.flush()

    async with session.begin():
        await _set_local_identity(session, user_id)
        await _require_platform_admin(session, user_id)
        await _set_local_tenant(session, tenant_id)
        yield TenantContext(
            user_id=user_id,
            tenant_id=tenant_id,
            company_id=company_id,
            is_platform_admin=True,
        )


@asynccontextmanager
async def audited_platform_provisioning_transaction(
    session: AsyncSession,
    *,
    user_id: UUID,
    tenant_id: UUID,
    reason: str,
    request_id: str | None,
) -> AsyncIterator[TenantContext]:
    if not reason.strip():
        raise ValueError("A non-empty reason is required for platform provisioning.")

    async with session.begin():
        await _set_local_identity(session, user_id)
        await _require_platform_admin(session, user_id)
        session.add(
            SecurityAuditLog(
                user_id=user_id,
                action="platform.tenant_provisioning_started",
                request_id=request_id,
                details={"tenant_id": str(tenant_id), "reason": reason},
            )
        )
        await session.flush()

    async with session.begin():
        await _set_local_identity(session, user_id)
        await _require_platform_admin(session, user_id)
        await _set_local_tenant(session, tenant_id)
        yield TenantContext(
            user_id=user_id,
            tenant_id=tenant_id,
            company_id=None,
            is_platform_admin=True,
        )


@asynccontextmanager
async def audited_platform_access_transaction(
    session: AsyncSession,
    *,
    user_id: UUID,
    action: str,
    request_id: str | None,
    details: dict[str, str],
) -> AsyncIterator[PlatformAdminAccessContext]:
    if not action.startswith("platform.") or not action[9:].replace("_", "").isalnum():
        raise ValueError("A valid platform audit action is required.")

    async with session.begin():
        await _set_local_identity(session, user_id)
        await _require_platform_admin(session, user_id)
        audit_event = SecurityAuditLog(
            user_id=user_id,
            action=action,
            request_id=request_id,
            details=details,
        )
        session.add(audit_event)
        await session.flush()
        audit_id = audit_event.id

    async with session.begin():
        await _set_local_identity(session, user_id)
        await _require_platform_admin(session, user_id)
        await session.execute(
            text("SELECT set_config('app.platform_audit_id', :audit_id, true)"),
            {"audit_id": str(audit_id)},
        )
        yield PlatformAdminAccessContext(user_id=user_id, audit_id=audit_id)
