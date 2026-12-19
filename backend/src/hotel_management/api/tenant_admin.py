from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.auth import _require_csrf, _settings, _validate_origin
from hotel_management.api.dependencies import (
    get_authenticated_user_id,
    get_tenant_database,
    require_permission,
)
from hotel_management.api.tenant_admin_schemas import (
    AddTenantMemberRequest,
    AssignTenantMemberRoleRequest,
    CreateTenantStaffAccountRequest,
    ProvisionTenantRequest,
    TenantMemberListResponse,
    TenantMemberResponse,
    TenantProvisionedResponse,
)
from hotel_management.db.session import get_db_session
from hotel_management.db.tenant import PlatformAdminRequired, TenantDatabase
from hotel_management.services.tenant_admin import (
    MembershipAlreadyExists,
    OwnerAccountUnavailable,
    OwnerEmailAlreadyExists,
    StaffAccountAlreadyExists,
    TenantMemberUnavailable,
    TenantOwnerRoleProtected,
    TenantRoleUnavailable,
    TenantSlugAlreadyExists,
    TenantStaffRoleUnavailable,
    add_tenant_member,
    assign_tenant_member_role,
    create_tenant_staff_account,
    list_tenant_members,
    provision_tenant,
)

router = APIRouter(tags=["tenant administration"])


@router.post(
    "/api/v1/super-admin/tenants",
    response_model=TenantProvisionedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def provision_tenant_route(
    payload: ProvisionTenantRequest,
    request: Request,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    reason: Annotated[str, Header(alias="X-Admin-Access-Reason", min_length=8, max_length=500)],
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> TenantProvisionedResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    if not reason.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="An access reason is required.",
        )
    try:
        result = await provision_tenant(
            session,
            platform_user_id=user_id,
            tenant_slug=payload.tenant_slug,
            legal_name=payload.legal_name,
            display_name=payload.display_name,
            owner_email=payload.owner_email,
            owner_display_name=payload.owner_display_name,
            temporary_password=payload.temporary_password.get_secret_value(),
            reason=reason,
            request_id=request_id,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc
    except OwnerAccountUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The owner account could not be created.",
        ) from exc
    except OwnerEmailAlreadyExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with the owner email already exists.",
        ) from exc
    except TenantSlugAlreadyExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The tenant slug is already in use.",
        ) from exc
    except TenantStaffRoleUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The tenant permission catalog is not ready.",
        ) from exc
    return TenantProvisionedResponse(
        tenant_id=result.tenant_id,
        tenant_slug=result.tenant_slug,
        company_id=result.company_id,
        owner_user_id=result.owner_user_id,
    )


@router.get(
    "/api/v1/tenants/members",
    response_model=TenantMemberListResponse,
)
async def tenant_members(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("tenant.memberships.manage"))],
) -> TenantMemberListResponse:
    members = await list_tenant_members(database)
    return TenantMemberListResponse(
        members=[
            TenantMemberResponse(
                membership_id=member.membership_id,
                user_id=member.user_id,
                email=member.email,
                display_name=member.display_name,
                status=member.status,
                role_code=member.role_code,
            )
            for member in members
        ]
    )


@router.post(
    "/api/v1/tenants/members",
    response_model=TenantMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_tenant_member_route(
    payload: AddTenantMemberRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("tenant.memberships.manage"))],
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> TenantMemberResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    try:
        member = await add_tenant_member(
            database,
            email=payload.email,
            role_code=payload.role_code,
            request_id=request_id,
        )
    except OwnerAccountUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="An active account with password credentials was not found.",
        ) from exc
    except MembershipAlreadyExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The user already has a membership in this tenant.",
        ) from exc
    except (TenantStaffRoleUnavailable, TenantRoleUnavailable) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The selected tenant role is not configured.",
        ) from exc
    return TenantMemberResponse(
        membership_id=member.membership_id,
        user_id=member.user_id,
        email=member.email,
        display_name=member.display_name,
        status=member.status,
        role_code=member.role_code,
    )


@router.post(
    "/api/v1/tenants/staff-accounts",
    response_model=TenantMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_tenant_staff_account_route(
    payload: CreateTenantStaffAccountRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("tenant.memberships.manage"))],
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> TenantMemberResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    try:
        member = await create_tenant_staff_account(
            database,
            display_name=payload.display_name,
            email=payload.email,
            temporary_password=payload.temporary_password.get_secret_value(),
            role_code=payload.role_code,
            request_id=request_id,
        )
    except StaffAccountAlreadyExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Add the existing account instead.",
        ) from exc
    except MembershipAlreadyExists as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The user already has a membership in this tenant.",
        ) from exc
    except (TenantStaffRoleUnavailable, TenantRoleUnavailable) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The selected tenant role is not configured.",
        ) from exc
    return TenantMemberResponse(
        membership_id=member.membership_id,
        user_id=member.user_id,
        email=member.email,
        display_name=member.display_name,
        status=member.status,
        role_code=member.role_code,
    )


@router.patch(
    "/api/v1/tenants/members/{user_id}/role",
    response_model=TenantMemberResponse,
)
async def assign_tenant_member_role_route(
    user_id: UUID,
    payload: AssignTenantMemberRoleRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("tenant.roles.manage"))],
    request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> TenantMemberResponse:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)
    try:
        member = await assign_tenant_member_role(
            database,
            user_id=user_id,
            role_code=payload.role_code,
            request_id=request_id,
        )
    except TenantMemberUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The active tenant member was not found.",
        ) from exc
    except TenantOwnerRoleProtected as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The tenant owner role cannot be changed here.",
        ) from exc
    except TenantRoleUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The selected tenant role is not configured.",
        ) from exc
    return TenantMemberResponse(
        membership_id=member.membership_id,
        user_id=member.user_id,
        email=member.email,
        display_name=member.display_name,
        status=member.status,
        role_code=member.role_code,
    )
