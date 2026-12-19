from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.core.config import Settings
from hotel_management.core.security import InvalidAccessToken, decode_access_token_state
from hotel_management.db.models import Permission, RolePermission, UserRole
from hotel_management.db.session import get_db_session
from hotel_management.db.tenant import (
    PlatformAdminRequired,
    TenantDatabase,
    TenantMembershipRequired,
    TenantNotFound,
    audited_platform_tenant_transaction,
    verified_tenant_transaction,
)


def _authenticated_user_id(request: Request, *, allow_password_change: bool) -> UUID:
    user_id = getattr(request.state, "user_id", None)
    if not isinstance(user_id, UUID):
        access_token = request.cookies.get("hotel_access")
        if access_token:
            try:
                settings = getattr(request.app.state, "settings", None)
                user_id, tenant_id, must_change_password = decode_access_token_state(
                    access_token,
                    settings=settings if isinstance(settings, Settings) else None,
                )
                request.state.user_id = user_id
                request.state.tenant_id = tenant_id
                request.state.must_change_password = must_change_password
            except InvalidAccessToken as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication is required.",
                ) from exc
    if not isinstance(user_id, UUID):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
        )
    if getattr(request.state, "must_change_password", False) and not allow_password_change:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A password change is required before continuing.",
        )
    return user_id


def get_authenticated_user_id(request: Request) -> UUID:
    return _authenticated_user_id(request, allow_password_change=False)


def get_authenticated_user_id_for_password_change(request: Request) -> UUID:
    return _authenticated_user_id(request, allow_password_change=True)


async def get_tenant_database(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    tenant_header: Annotated[UUID | None, Header(alias="X-Tenant-ID")] = None,
) -> AsyncIterator[TenantDatabase]:
    user_id = get_authenticated_user_id(request)
    token_tenant_id = getattr(request.state, "tenant_id", None)
    if isinstance(token_tenant_id, UUID):
        if tenant_header is not None and tenant_header != token_tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The requested tenant does not match the authenticated session.",
            )
        tenant_id = token_tenant_id
    elif token_tenant_id is None and request.cookies.get("hotel_access"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Select an active tenant before accessing tenant data.",
        )
    elif tenant_header is not None:
        tenant_id = tenant_header
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Select an active tenant before accessing tenant data.",
        )
    try:
        async with verified_tenant_transaction(
            session,
            user_id=user_id,
            tenant_id=tenant_id,
        ) as context:
            yield TenantDatabase(session=session, context=context)
    except TenantMembershipRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active membership is required for this tenant.",
        ) from exc


async def get_super_admin_tenant_database(
    request: Request,
    tenant_id: Annotated[UUID, Header(alias="X-Tenant-ID")],
    reason: Annotated[str, Header(alias="X-Admin-Access-Reason", min_length=8, max_length=500)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> AsyncIterator[TenantDatabase]:
    user_id = get_authenticated_user_id(request)
    if not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="An access reason is required.",
        )
    try:
        async with audited_platform_tenant_transaction(
            session,
            user_id=user_id,
            tenant_id=tenant_id,
            reason=reason,
            request_id=request_id,
        ) as context:
            yield TenantDatabase(session=session, context=context)
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    except TenantNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found.",
        ) from exc


def require_permission(permission_code: str):
    return require_any_permission(permission_code)


def require_any_permission(*permission_codes: str):
    if not permission_codes:
        raise ValueError("At least one permission code is required.")

    async def dependency(
        database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    ) -> None:
        permitted = await database.session.scalar(
            select(Permission.id)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(
                UserRole,
                (UserRole.tenant_id == RolePermission.tenant_id)
                & (UserRole.role_id == RolePermission.role_id),
            )
            .where(
                Permission.code.in_(permission_codes),
                RolePermission.tenant_id == database.context.tenant_id,
                UserRole.user_id == database.context.user_id,
            )
            .limit(1)
        )
        if permitted is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The required permission is not assigned.",
            )

    return dependency
