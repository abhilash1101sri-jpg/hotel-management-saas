from __future__ import annotations

import asyncio
import getpass
import sys
from uuid import uuid4

from sqlalchemy import insert, select, text, update
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from hotel_management.core.config import Settings, get_settings
from hotel_management.core.security import hash_password
from hotel_management.core.validation import normalize_email
from hotel_management.db.models import PasswordResetToken, RefreshToken, SecurityAuditLog, User

_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
_MIN_PASSWORD_LENGTH = 12
_MAX_PASSWORD_LENGTH = 1024


class LocalPasswordResetError(Exception):
    pass


def validate_local_reset_settings(settings: Settings) -> URL:
    if settings.environment.casefold() != "development":
        raise LocalPasswordResetError("This utility is available only in development.")
    if not settings.local_password_reset_enabled:
        raise LocalPasswordResetError(
            "Set LOCAL_PASSWORD_RESET_ENABLED=true to explicitly enable this local utility."
        )
    if not settings.database_url or not settings.local_admin_database_url:
        raise LocalPasswordResetError(
            "DATABASE_URL and LOCAL_ADMIN_DATABASE_URL must both be configured."
        )

    runtime_url = make_url(settings.database_url)
    admin_url = make_url(settings.local_admin_database_url)
    if runtime_url.drivername != "postgresql+asyncpg" or admin_url.drivername != (
        "postgresql+asyncpg"
    ):
        raise LocalPasswordResetError("Both database URLs must use postgresql+asyncpg.")
    if (
        (runtime_url.host or "").casefold() not in _LOOPBACK_HOSTS
        or (admin_url.host or "").casefold() not in _LOOPBACK_HOSTS
    ):
        raise LocalPasswordResetError("This utility only allows loopback PostgreSQL connections.")
    if runtime_url.database != admin_url.database:
        raise LocalPasswordResetError(
            "LOCAL_ADMIN_DATABASE_URL must point to the same database as DATABASE_URL."
        )

    try:
        settings.ensure_separate_database_roles()
    except RuntimeError as exc:
        raise LocalPasswordResetError(str(exc)) from exc
    return admin_url


def validate_new_password(password: str, confirmation: str) -> None:
    if len(password) < _MIN_PASSWORD_LENGTH:
        raise LocalPasswordResetError("The password must be at least 12 characters.")
    if len(password) > _MAX_PASSWORD_LENGTH:
        raise LocalPasswordResetError("The password cannot exceed 1024 characters.")
    if password != confirmation:
        raise LocalPasswordResetError("The passwords do not match.")


async def apply_password_reset(
    connection: AsyncConnection,
    *,
    email: str,
    new_password: str,
) -> None:
    role_result = await connection.execute(
        text(
            """
            SELECT current_database(), role.rolsuper OR role.rolbypassrls
            FROM pg_roles AS role
            WHERE role.rolname = current_user
            """
        )
    )
    database_name, can_bypass_rls = role_result.one()
    if database_name != connection.engine.url.database:
        raise LocalPasswordResetError("Connected database does not match the configured database.")
    if not can_bypass_rls:
        raise LocalPasswordResetError(
            "LOCAL_ADMIN_DATABASE_URL must use a PostgreSQL superuser or BYPASSRLS role."
        )

    user_result = await connection.execute(
        select(User.id, User.status)
        .where(User.normalized_email == email)
        .with_for_update()
    )
    user = user_result.one_or_none()
    if user is None or user.status != "active":
        raise LocalPasswordResetError("No active account exists for that email.")

    user_id = user.id
    now = text("transaction_timestamp()")
    await connection.execute(
        update(User)
        .where(User.id == user_id)
        .values(
            password_hash=hash_password(new_password),
            must_change_password=True,
            updated_at=now,
        )
    )
    await connection.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await connection.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    await connection.execute(
        insert(SecurityAuditLog).values(
            user_id=user_id,
            action="auth.local_password_reset",
            request_id=str(uuid4()),
            details={
                "method": "local_operator_cli",
                "sessions_revoked": True,
                "reset_tokens_invalidated": True,
                "must_change_password": True,
            },
        )
    )


async def reset_local_password(settings: Settings, email: str, new_password: str) -> None:
    admin_url = validate_local_reset_settings(settings)
    engine = create_async_engine(admin_url, hide_parameters=True, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            await apply_password_reset(
                connection,
                email=email,
                new_password=new_password,
            )
    finally:
        await engine.dispose()


def main() -> int:
    try:
        settings = get_settings()
        validate_local_reset_settings(settings)
        email = normalize_email(input("Account email: "))
        password = getpass.getpass("New password: ")
        confirmation = getpass.getpass("Confirm new password: ")
        validate_new_password(password, confirmation)
        asyncio.run(reset_local_password(settings, email, password))
    except (LocalPasswordResetError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print("Password reset. Sign in with the new password and change it when prompted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
