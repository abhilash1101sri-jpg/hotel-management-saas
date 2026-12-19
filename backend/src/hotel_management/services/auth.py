from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
import smtplib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from urllib.parse import quote
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.core.config import Settings, get_settings
from hotel_management.core.security import create_access_token, hash_password, verify_password
from hotel_management.db.models import (
    Company,
    PasswordResetToken,
    PlatformAdminGrant,
    RefreshToken,
    SecurityAuditLog,
    Tenant,
    User,
    UserMembership,
)
from hotel_management.db.tenant import TenantMembershipRequired, verified_tenant_transaction
from hotel_management.services.email_delivery import (
    EmailDeliveryUnavailable,
    send_email_message,
)

logger = logging.getLogger(__name__)
_DUMMY_PASSWORD_HASH = hash_password("not-a-real-user-password")


class PasswordResetDeliveryUnavailable(Exception):
    pass


class InvalidTenantSelection(Exception):
    pass


@dataclass(frozen=True)
class AuthTokenPair:
    access_token: str
    refresh_token: str
    user_id: UUID
    tenant_id: UUID | None


@dataclass(frozen=True)
class AuthIdentity:
    user: dict[str, str | UUID]
    memberships: list[dict[str, str | UUID]]
    is_platform_admin: bool
    must_change_password: bool


def _token_hash(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


async def _set_user_context(session: AsyncSession, user_id: UUID) -> None:
    from sqlalchemy import text

    await session.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


async def _set_tenant_context(session: AsyncSession, tenant_id: UUID) -> None:
    from sqlalchemy import text

    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )


def _audit(
    session: AsyncSession,
    *,
    action: str,
    user_id: UUID | None,
    request_id: str | None,
    details: dict[str, str | bool | None],
) -> None:
    session.add(
        SecurityAuditLog(
            user_id=user_id,
            action=action,
            request_id=request_id,
            details=details,
        )
    )


async def _get_identity(session: AsyncSession, user_id: UUID) -> AuthIdentity | None:
    await _set_user_context(session, user_id)
    user = await session.scalar(select(User).where(User.id == user_id, User.status == "active"))
    if user is None:
        return None

    is_platform_admin = (
        await session.scalar(
            select(PlatformAdminGrant.user_id).where(
                PlatformAdminGrant.user_id == user_id,
                PlatformAdminGrant.status == "active",
            )
        )
        is not None
    )
    memberships = await session.execute(
        select(UserMembership.tenant_id, UserMembership.company_id).where(
            UserMembership.user_id == user_id,
            UserMembership.status == "active",
        )
    )
    tenant_memberships: list[dict[str, str | UUID]] = []
    for tenant_id, company_id in memberships:
        await _set_tenant_context(session, tenant_id)
        tenant = await session.scalar(
            select(Tenant).where(Tenant.id == tenant_id, Tenant.status == "active")
        )
        company = await session.scalar(
            select(Company).where(
                Company.tenant_id == tenant_id,
                Company.id == company_id,
                Company.status == "active",
            )
        )
        if tenant is not None and company is not None:
            tenant_memberships.append(
                {
                    "tenant_id": tenant.id,
                    "tenant_slug": tenant.slug,
                    "company_id": company.id,
                    "company_name": company.display_name,
                }
            )

    return AuthIdentity(
        user={"id": user.id, "email": user.normalized_email, "display_name": user.display_name},
        memberships=tenant_memberships,
        is_platform_admin=is_platform_admin,
        must_change_password=user.must_change_password,
    )


async def authenticate(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    request_id: str | None,
    settings: Settings | None = None,
) -> tuple[AuthIdentity, AuthTokenPair] | None:
    app_settings = settings or get_settings()
    async with session.begin():
        user = await session.scalar(select(User).where(User.normalized_email == email))
        password_matches = verify_password(
            password,
            user.password_hash if user is not None else _DUMMY_PASSWORD_HASH,
        )
        if user is None or user.status != "active" or not password_matches:
            _audit(
                session,
                action="auth.login_failed",
                user_id=user.id if user is not None else None,
                request_id=request_id,
                details={"reason": "invalid_credentials"},
            )
            return None

        identity = await _get_identity(session, user.id)
        if identity is None:
            _audit(
                session,
                action="auth.login_failed",
                user_id=user.id,
                request_id=request_id,
                details={"reason": "inactive_user"},
            )
            return None

        refresh_token = secrets.token_urlsafe(48)
        now = datetime.now(UTC)
        session.add(
            RefreshToken(
                user_id=user.id,
                token_hash=_token_hash(refresh_token),
                family_id=uuid4(),
                expires_at=now + timedelta(days=app_settings.refresh_token_ttl_days),
            )
        )
        _audit(
            session,
            action="auth.login_succeeded",
            user_id=user.id,
            request_id=request_id,
            details={"membership_count": len(identity.memberships)},
        )
        token_pair = AuthTokenPair(
            access_token=create_access_token(
                user_id=user.id,
                must_change_password=identity.must_change_password,
                settings=app_settings,
            ),
            refresh_token=refresh_token,
            user_id=user.id,
            tenant_id=None,
        )
        return identity, token_pair


async def get_identity(session: AsyncSession, user_id: UUID) -> AuthIdentity | None:
    async with session.begin():
        return await _get_identity(session, user_id)


async def select_tenant(
    session: AsyncSession,
    *,
    user_id: UUID,
    tenant_id: UUID,
    refresh_token: str,
    request_id: str | None,
    settings: Settings | None = None,
) -> AuthTokenPair:
    app_settings = settings or get_settings()
    token_hash = _token_hash(refresh_token)
    try:
        async with verified_tenant_transaction(
            session,
            user_id=user_id,
            tenant_id=tenant_id,
        ):
            token = await session.scalar(
                select(RefreshToken)
                .where(
                    RefreshToken.user_id == user_id,
                    RefreshToken.token_hash == token_hash,
                    RefreshToken.revoked_at.is_(None),
                    RefreshToken.expires_at > datetime.now(UTC),
                )
                .with_for_update()
            )
            if token is None:
                raise InvalidTenantSelection
            token.current_tenant_id = tenant_id
            _audit(
                session,
                action="auth.tenant_selected",
                user_id=user_id,
                request_id=request_id,
                details={"tenant_id": str(tenant_id)},
            )
    except (TenantMembershipRequired, InvalidTenantSelection) as exc:
        async with session.begin():
            _audit(
                session,
                action="auth.tenant_selection_failed",
                user_id=user_id,
                request_id=request_id,
                details={"tenant_id": str(tenant_id)},
            )
        raise InvalidTenantSelection from exc

    return AuthTokenPair(
        access_token=create_access_token(
            user_id=user_id,
            tenant_id=tenant_id,
            settings=app_settings,
        ),
        refresh_token=refresh_token,
        user_id=user_id,
        tenant_id=tenant_id,
    )


async def rotate_refresh_token(
    session: AsyncSession,
    *,
    raw_token: str,
    request_id: str | None,
    settings: Settings | None = None,
) -> AuthTokenPair | None:
    app_settings = settings or get_settings()
    now = datetime.now(UTC)
    async with session.begin():
        token = await session.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == _token_hash(raw_token))
            .with_for_update()
        )
        if token is None:
            return None
        if token.revoked_at is not None:
            await session.execute(
                update(RefreshToken)
                .where(RefreshToken.family_id == token.family_id)
                .values(revoked_at=now)
            )
            _audit(
                session,
                action="auth.refresh_reuse_detected",
                user_id=token.user_id,
                request_id=request_id,
                details={"family_id": str(token.family_id)},
            )
            return None
        if token.expires_at <= now:
            token.revoked_at = now
            _audit(
                session,
                action="auth.refresh_expired",
                user_id=token.user_id,
                request_id=request_id,
                details={},
            )
            return None

        user = await session.scalar(select(User).where(User.id == token.user_id))
        user_status = user.status if user is not None else None
        if user_status != "active":
            token.revoked_at = now
            _audit(
                session,
                action="auth.refresh_denied",
                user_id=token.user_id,
                request_id=request_id,
                details={"reason": "inactive_user"},
            )
            return None

        selected_tenant_id = token.current_tenant_id
        if selected_tenant_id is not None:
            await _set_user_context(session, token.user_id)
            membership = await session.scalar(
                select(UserMembership).where(
                    UserMembership.user_id == token.user_id,
                    UserMembership.tenant_id == selected_tenant_id,
                    UserMembership.status == "active",
                )
            )
            await _set_tenant_context(session, selected_tenant_id)
            tenant_status = await session.scalar(
                select(Tenant.status).where(Tenant.id == selected_tenant_id)
            )
            company_status = (
                await session.scalar(
                    select(Company.status).where(
                        Company.tenant_id == selected_tenant_id,
                        Company.id == membership.company_id,
                    )
                )
                if membership is not None
                else None
            )
            if tenant_status != "active" or company_status != "active":
                selected_tenant_id = None
                _audit(
                    session,
                    action="auth.refresh_tenant_cleared",
                    user_id=token.user_id,
                    request_id=request_id,
                    details={},
                )

        next_raw_token = secrets.token_urlsafe(48)
        token.revoked_at = now
        next_token = RefreshToken(
            user_id=token.user_id,
            token_hash=_token_hash(next_raw_token),
            family_id=token.family_id,
            current_tenant_id=selected_tenant_id,
            expires_at=now + timedelta(days=app_settings.refresh_token_ttl_days),
        )
        session.add(next_token)
        _audit(
            session,
            action="auth.refresh_succeeded",
            user_id=token.user_id,
            request_id=request_id,
            details={},
        )
        access = create_access_token(
            user_id=token.user_id,
            tenant_id=selected_tenant_id,
            must_change_password=user.must_change_password,
            settings=app_settings,
        )
        return AuthTokenPair(
            access_token=access,
            refresh_token=next_raw_token,
            user_id=token.user_id,
            tenant_id=selected_tenant_id,
        )


async def revoke_refresh_token(
    session: AsyncSession,
    *,
    raw_token: str | None,
    user_id: UUID | None,
    request_id: str | None,
) -> None:
    if raw_token is None:
        return
    async with session.begin():
        token = await session.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == _token_hash(raw_token))
            .with_for_update()
        )
        if token is not None and token.revoked_at is None:
            token.revoked_at = datetime.now(UTC)
            _audit(
                session,
                action="auth.logout",
                user_id=user_id or token.user_id,
                request_id=request_id,
                details={},
            )


def _send_password_reset_email(
    *,
    email: str,
    token: str,
    settings: Settings,
) -> None:
    if not settings.smtp_host or not settings.smtp_from_email or not settings.password_reset_url:
        raise PasswordResetDeliveryUnavailable

    message = EmailMessage()
    message["Subject"] = "Reset your Hotel Management password"
    message["From"] = settings.smtp_from_email
    message["To"] = email
    message.set_content(
        "Use this link to reset your password. The link expires in 30 minutes:\n"
        f"{settings.password_reset_url}?token={quote(token)}\n"
    )
    try:
        send_email_message(message, settings)
    except EmailDeliveryUnavailable as exc:
        raise PasswordResetDeliveryUnavailable from exc


async def request_password_reset(
    session: AsyncSession,
    *,
    email: str,
    request_id: str | None,
    settings: Settings | None = None,
) -> None:
    app_settings = settings or get_settings()
    if not (
        app_settings.smtp_host and app_settings.smtp_from_email and app_settings.password_reset_url
    ):
        raise PasswordResetDeliveryUnavailable

    raw_token = secrets.token_urlsafe(48)
    async with session.begin():
        user = await session.scalar(select(User).where(User.normalized_email == email))
        if user is None or user.status != "active":
            _audit(
                session,
                action="auth.password_reset_requested",
                user_id=None,
                request_id=request_id,
                details={"account_found": False},
            )
            return
        session.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=_token_hash(raw_token),
                expires_at=datetime.now(UTC) + timedelta(minutes=30),
            )
        )
        _audit(
            session,
            action="auth.password_reset_requested",
            user_id=user.id,
            request_id=request_id,
            details={"account_found": True},
        )

    try:
        await asyncio.to_thread(
            _send_password_reset_email,
            email=email,
            token=raw_token,
            settings=app_settings,
        )
    except (OSError, smtplib.SMTPException, PasswordResetDeliveryUnavailable) as exc:
        logger.exception("Password reset email delivery failed", extra={"request_id": request_id})
        async with session.begin():
            _audit(
                session,
                action="auth.password_reset_delivery_failed",
                user_id=user.id,
                request_id=request_id,
                details={"error_type": type(exc).__name__},
            )
        raise PasswordResetDeliveryUnavailable from exc


async def reset_password(
    session: AsyncSession,
    *,
    raw_token: str,
    new_password: str,
    request_id: str | None,
) -> bool:
    password_hash = hash_password(new_password)
    now = datetime.now(UTC)
    async with session.begin():
        reset_token = await session.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == _token_hash(raw_token))
            .with_for_update()
        )
        if reset_token is None or reset_token.used_at is not None or reset_token.expires_at <= now:
            _audit(
                session,
                action="auth.password_reset_failed",
                user_id=reset_token.user_id if reset_token is not None else None,
                request_id=request_id,
                details={"reason": "invalid_or_expired_token"},
            )
            return False

        user = await session.scalar(select(User).where(User.id == reset_token.user_id))
        if user is None or user.status != "active":
            _audit(
                session,
                action="auth.password_reset_failed",
                user_id=reset_token.user_id,
                request_id=request_id,
                details={"reason": "inactive_user"},
            )
            return False
        user.password_hash = password_hash
        user.must_change_password = False
        reset_token.used_at = now
        await session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        _audit(
            session,
            action="auth.password_reset_succeeded",
            user_id=user.id,
            request_id=request_id,
            details={"sessions_revoked": True},
        )
        return True


async def change_password(
    session: AsyncSession,
    *,
    user_id: UUID,
    current_password: str,
    new_password: str,
    request_id: str | None,
) -> bool:
    new_password_hash = hash_password(new_password)
    now = datetime.now(UTC)
    async with session.begin():
        user = await session.scalar(select(User).where(User.id == user_id).with_for_update())
        if (
            user is None
            or user.status != "active"
            or not verify_password(current_password, user.password_hash)
            or verify_password(new_password, user.password_hash)
        ):
            _audit(
                session,
                action="auth.password_change_failed",
                user_id=user_id,
                request_id=request_id,
                details={"reason": "invalid_credentials"},
            )
            return False

        user.password_hash = new_password_hash
        user.must_change_password = False
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        _audit(
            session,
            action="auth.password_changed",
            user_id=user_id,
            request_id=request_id,
            details={"sessions_revoked": True},
        )
        return True
