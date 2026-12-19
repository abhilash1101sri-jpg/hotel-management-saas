from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from hotel_management.core.config import Settings, get_settings

_password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


class InvalidAccessToken(Exception):
    pass


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_access_token(
    *,
    user_id: UUID,
    tenant_id: UUID | None = None,
    must_change_password: bool = False,
    settings: Settings | None = None,
) -> str:
    app_settings = settings or get_settings()
    secret = app_settings.access_token_secret
    if secret is None:
        raise RuntimeError("ACCESS_TOKEN_SECRET must be configured before issuing access tokens.")
    now = int(datetime.now(UTC).timestamp())
    return jwt.encode(
        {
            "sub": str(user_id),
            "tid": str(tenant_id) if tenant_id else None,
            "must_change_password": must_change_password,
            "iat": now,
            "exp": now + app_settings.access_token_ttl_seconds,
            "jti": str(uuid4()),
            "iss": app_settings.app_name,
            "aud": "hotel-management-api",
        },
        secret,
        algorithm="HS256",
    )


def decode_access_token(
    token: str,
    *,
    settings: Settings | None = None,
) -> tuple[UUID, UUID | None]:
    user_id, tenant_id, _ = decode_access_token_state(token, settings=settings)
    return user_id, tenant_id


def decode_access_token_state(
    token: str,
    *,
    settings: Settings | None = None,
) -> tuple[UUID, UUID | None, bool]:
    app_settings = settings or get_settings()
    secret = app_settings.access_token_secret
    if secret is None:
        raise RuntimeError(
            "ACCESS_TOKEN_SECRET must be configured before validating access tokens."
        )
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            audience="hotel-management-api",
            issuer=app_settings.app_name,
            options={"require": ["sub", "iat", "exp", "jti", "iss", "aud"]},
        )
        if "tid" not in claims:
            raise KeyError("tid")
        user_id = UUID(claims["sub"])
        tenant_id = UUID(claims["tid"]) if claims["tid"] is not None else None
        must_change_password = claims.get("must_change_password", False)
        if not isinstance(must_change_password, bool):
            raise TypeError("must_change_password")
    except (jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
        raise InvalidAccessToken from exc
    return user_id, tenant_id, must_change_password
