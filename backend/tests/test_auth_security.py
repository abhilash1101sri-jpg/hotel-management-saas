from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from starlette.requests import Request

from hotel_management.api.auth import _new_csrf_token, _require_csrf
from hotel_management.api.auth_schemas import ChangePasswordRequest, LoginRequest
from hotel_management.api.dependencies import get_authenticated_user_id
from hotel_management.core.config import Settings
from hotel_management.core.security import (
    InvalidAccessToken,
    create_access_token,
    decode_access_token,
    decode_access_token_state,
    hash_password,
    verify_password,
)


def test_argon2id_password_hash_verifies_without_storing_plaintext() -> None:
    password = "correct horse battery staple"
    password_hash = hash_password(password)

    assert password_hash.startswith("$argon2id$")
    assert password_hash != password
    assert verify_password(password, password_hash)
    assert not verify_password("incorrect password", password_hash)
    assert not verify_password(password, None)


def test_access_token_contains_and_round_trips_user_and_tenant() -> None:
    settings = Settings(access_token_secret="s" * 48)
    user_id = uuid4()
    tenant_id = uuid4()

    token = create_access_token(user_id=user_id, tenant_id=tenant_id, settings=settings)

    assert decode_access_token(token, settings=settings) == (user_id, tenant_id)


def test_access_token_without_selected_tenant_round_trips_user() -> None:
    settings = Settings(access_token_secret="s" * 48)
    user_id = uuid4()

    token = create_access_token(user_id=user_id, settings=settings)

    assert decode_access_token(token, settings=settings) == (user_id, None)


def test_access_token_carries_required_password_change_state() -> None:
    settings = Settings(access_token_secret="s" * 48)
    user_id = uuid4()
    token = create_access_token(
        user_id=user_id,
        must_change_password=True,
        settings=settings,
    )

    assert decode_access_token_state(token, settings=settings) == (user_id, None, True)


def test_authenticated_api_dependency_blocks_temporary_password_sessions() -> None:
    settings = Settings(access_token_secret="s" * 48)
    user_id = uuid4()
    token = create_access_token(
        user_id=user_id,
        must_change_password=True,
        settings=settings,
    )
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/super-admin/dashboard",
            "query_string": b"",
            "headers": [(b"cookie", f"hotel_access={token}".encode())],
            "app": SimpleNamespace(state=SimpleNamespace(settings=settings)),
        }
    )

    with pytest.raises(HTTPException) as error:
        get_authenticated_user_id(request)
    assert error.value.status_code == 403


def test_access_token_rejects_missing_tenant_claim() -> None:
    settings = Settings(access_token_secret="s" * 48)
    user_id = uuid4()
    token = create_access_token(user_id=user_id, settings=settings)
    claims = jwt.decode(token, options={"verify_signature": False})
    del claims["tid"]
    token_without_tenant = jwt.encode(
        claims,
        settings.access_token_secret,
        algorithm="HS256",
    )

    with pytest.raises(InvalidAccessToken):
        decode_access_token(token_without_tenant, settings=settings)


def test_access_token_rejects_wrong_secret_and_expired_tokens() -> None:
    settings = Settings(access_token_secret="s" * 48)
    other_settings = Settings(access_token_secret="x" * 48)
    user_id = uuid4()
    token = create_access_token(user_id=user_id, settings=settings)

    with pytest.raises(InvalidAccessToken):
        decode_access_token(token, settings=other_settings)

    expired = jwt.encode(
        {
            "sub": str(user_id),
            "tid": None,
            "iat": 1,
            "exp": 2,
            "jti": str(uuid4()),
            "iss": settings.app_name,
            "aud": "hotel-management-api",
        },
        settings.access_token_secret,
        algorithm="HS256",
    )
    with pytest.raises(InvalidAccessToken):
        decode_access_token(expired, settings=settings)


def test_empty_development_secrets_are_normalized_and_weak_secrets_rejected() -> None:
    settings = Settings(access_token_secret="", cookie_domain="")

    assert settings.access_token_secret is None
    assert settings.cookie_domain is None
    with pytest.raises(ValidationError):
        Settings(access_token_secret="too-short")


def test_csrf_double_submit_token_is_signed_and_tampering_is_rejected() -> None:
    settings = Settings(access_token_secret="s" * 48)
    token = _new_csrf_token(settings)

    def request_with_csrf(value: str) -> Request:
        return Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/v1/auth/logout",
                "query_string": b"",
                "headers": [
                    (b"cookie", f"hotel_csrf={value}".encode()),
                    (b"x-csrf-token", value.encode()),
                ],
            }
        )

    _require_csrf(request_with_csrf(token), settings)
    with pytest.raises(HTTPException) as error:
        _require_csrf(request_with_csrf("forged-token"), settings)
    assert error.value.status_code == 403


def test_login_email_is_normalized_and_rejects_header_injection() -> None:
    request = LoginRequest(email=" Hotel.User@Example.Test ", password="pass")

    assert request.email == "hotel.user@example.test"
    with pytest.raises(ValidationError):
        LoginRequest(email="user@example.test\r\nBcc:attacker@example.test", password="pass")


def test_change_password_schema_masks_plaintext_passwords() -> None:
    payload = ChangePasswordRequest(
        currentPassword="temporary-password",
        newPassword="new-secure-password",
    )

    assert "temporary-password" not in repr(payload)
    assert "new-secure-password" not in repr(payload)
