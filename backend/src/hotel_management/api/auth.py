from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.auth_schemas import (
    AuthenticatedUserResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    MembershipResponse,
    MeResponse,
    MessageResponse,
    ResetPasswordRequest,
    SelectTenantRequest,
)
from hotel_management.api.dependencies import (
    get_authenticated_user_id,
    get_authenticated_user_id_for_password_change,
)
from hotel_management.core.config import Settings, get_settings
from hotel_management.core.rate_limit import login_rate_limiter
from hotel_management.core.security import InvalidAccessToken, decode_access_token
from hotel_management.db.session import get_db_session
from hotel_management.services.auth import (
    AuthIdentity,
    InvalidTenantSelection,
    PasswordResetDeliveryUnavailable,
    authenticate,
    change_password,
    get_identity,
    request_password_reset,
    reset_password,
    revoke_refresh_token,
    rotate_refresh_token,
    select_tenant,
)

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
_ACCESS_COOKIE = "hotel_access"
_REFRESH_COOKIE = "hotel_refresh"
_CSRF_COOKIE = "hotel_csrf"
_AUTH_COOKIE_PATH = "/api/v1/auth"


def _settings(request: Request) -> Settings:
    settings = getattr(request.app.state, "settings", None)
    return settings if isinstance(settings, Settings) else get_settings()


def _validate_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The request origin is not allowed.",
        )


def _new_csrf_token(settings: Settings) -> str:
    secret = settings.access_token_secret
    if secret is None:
        raise RuntimeError("ACCESS_TOKEN_SECRET must be configured before issuing CSRF tokens.")
    nonce = secrets.token_urlsafe(32)
    signature = hmac.new(
        secret.encode("utf-8"),
        f"hotel-csrf:{nonce}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{nonce}.{signature}"


def _require_csrf(request: Request, settings: Settings) -> None:
    cookie_token = request.cookies.get(_CSRF_COOKIE)
    header_token = request.headers.get("x-csrf-token")
    if (
        not cookie_token
        or not header_token
        or not secrets.compare_digest(cookie_token, header_token)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A valid CSRF token is required.",
        )
    nonce, separator, supplied_signature = cookie_token.rpartition(".")
    secret = settings.access_token_secret
    if not separator or not nonce or secret is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A valid CSRF token is required.",
        )
    expected_signature = hmac.new(
        secret.encode("utf-8"),
        f"hotel-csrf:{nonce}".encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(supplied_signature, expected_signature):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A valid CSRF token is required.",
        )


def _set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    settings: Settings,
) -> None:
    secure = settings.environment.casefold() not in {"development", "test"}
    response.set_cookie(
        _ACCESS_COOKIE,
        access_token,
        max_age=settings.access_token_ttl_seconds,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
        domain=settings.cookie_domain,
    )
    response.set_cookie(
        _REFRESH_COOKIE,
        refresh_token,
        max_age=settings.refresh_token_ttl_days * 24 * 60 * 60,
        httponly=True,
        secure=secure,
        samesite="lax",
        path=_AUTH_COOKIE_PATH,
        domain=settings.cookie_domain,
    )
    response.set_cookie(
        _CSRF_COOKIE,
        _new_csrf_token(settings),
        max_age=settings.refresh_token_ttl_days * 24 * 60 * 60,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
        domain=settings.cookie_domain,
    )


def _clear_auth_cookies(response: Response, *, settings: Settings) -> None:
    secure = settings.environment.casefold() not in {"development", "test"}
    for name, path, httponly in (
        (_ACCESS_COOKIE, "/", True),
        (_REFRESH_COOKIE, _AUTH_COOKIE_PATH, True),
        (_CSRF_COOKIE, "/", False),
    ):
        response.delete_cookie(
            name,
            path=path,
            httponly=httponly,
            secure=secure,
            samesite="lax",
            domain=settings.cookie_domain,
        )


def _identity_response(
    identity: AuthIdentity,
    *,
    selected_tenant_id: UUID | None,
) -> LoginResponse:
    return LoginResponse(
        user=AuthenticatedUserResponse(**identity.user),
        memberships=[MembershipResponse(**membership) for membership in identity.memberships],
        selected_tenant_id=selected_tenant_id,
        is_platform_admin=identity.is_platform_admin,
        must_change_password=identity.must_change_password,
    )


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> LoginResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    client_ip = request.client.host if request.client else "unknown"
    limiter_key = (client_ip, payload.email.casefold())
    if not login_rate_limiter.is_allowed(limiter_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Try again later.",
        )
    authenticated = await authenticate(
        session,
        email=payload.email,
        password=payload.password,
        request_id=request_id,
        settings=settings,
    )
    if authenticated is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    identity, tokens = authenticated
    _set_auth_cookies(
        response,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        settings=settings,
    )
    return _identity_response(identity, selected_tenant_id=None)


@router.post("/refresh", response_model=MessageResponse)
async def refresh(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    refresh_cookie: Annotated[str | None, Cookie(alias=_REFRESH_COOKIE)] = None,
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> MessageResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    if refresh_cookie is None:
        _clear_auth_cookies(response, settings=settings)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired.")
    tokens = await rotate_refresh_token(
        session,
        raw_token=refresh_cookie,
        request_id=request_id,
        settings=settings,
    )
    if tokens is None:
        _clear_auth_cookies(response, settings=settings)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired.")
    _set_auth_cookies(
        response,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        settings=settings,
    )
    return MessageResponse(message="Session refreshed.")


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    refresh_cookie: Annotated[str | None, Cookie(alias=_REFRESH_COOKIE)] = None,
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> MessageResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    user_id: UUID | None = None
    access_cookie = request.cookies.get(_ACCESS_COOKIE)
    if access_cookie:
        try:
            user_id, _ = decode_access_token(access_cookie, settings=settings)
        except InvalidAccessToken:
            pass
    await revoke_refresh_token(
        session,
        raw_token=refresh_cookie,
        user_id=user_id,
        request_id=request_id,
    )
    _clear_auth_cookies(response, settings=settings)
    return MessageResponse(message="Signed out.")


@router.get("/me", response_model=MeResponse)
async def me(
    user_id: Annotated[UUID, Depends(get_authenticated_user_id_for_password_change)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
) -> MeResponse:
    identity = await get_identity(session, user_id)
    if identity is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive.")
    selected_tenant_id = getattr(request.state, "tenant_id", None)
    return _identity_response(identity, selected_tenant_id=selected_tenant_id)


@router.post("/change-password", response_model=MessageResponse)
async def change_password_route(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id_for_password_change)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> MessageResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    if not await change_password(
        session,
        user_id=user_id,
        current_password=payload.current_password.get_secret_value(),
        new_password=payload.new_password.get_secret_value(),
        request_id=request_id,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verify your current password and choose a different new password.",
        )
    _clear_auth_cookies(response, settings=settings)
    return MessageResponse(message="Password updated. Sign in with your new password.")


@router.post("/select-tenant", response_model=MessageResponse)
async def select_tenant_route(
    payload: SelectTenantRequest,
    request: Request,
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    refresh_cookie: Annotated[str | None, Cookie(alias=_REFRESH_COOKIE)] = None,
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> MessageResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    if refresh_cookie is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired.")
    try:
        tokens = await select_tenant(
            session,
            user_id=user_id,
            tenant_id=payload.tenant_id,
            refresh_token=refresh_cookie,
            request_id=request_id,
            settings=settings,
        )
    except InvalidTenantSelection as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active membership is required for this tenant.",
        ) from exc
    _set_auth_cookies(
        response,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        settings=settings,
    )
    return MessageResponse(message="Tenant selected.")


@router.post("/forgot-password", response_model=MessageResponse, status_code=202)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> MessageResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    try:
        await request_password_reset(
            session,
            email=payload.email,
            request_id=request_id,
            settings=settings,
        )
    except PasswordResetDeliveryUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset delivery is unavailable.",
        ) from exc
    return MessageResponse(
        message="If the account exists, password reset instructions will be sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password_route(
    payload: ResetPasswordRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> MessageResponse:
    _validate_origin(request, _settings(request))
    if not await reset_password(
        session,
        raw_token=payload.token,
        new_password=payload.new_password,
        request_id=request_id,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The reset token is invalid or expired.",
        )
    return MessageResponse(message="Password updated. Sign in with your new password.")
