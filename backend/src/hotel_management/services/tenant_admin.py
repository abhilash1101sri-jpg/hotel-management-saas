from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.core.security import hash_password
from hotel_management.db.models import (
    AuditLog,
    Company,
    Permission,
    Role,
    RolePermission,
    Tenant,
    User,
    UserMembership,
    UserRole,
)
from hotel_management.db.tenant import (
    TenantDatabase,
    audited_platform_provisioning_transaction,
)

_STAFF_PERMISSION_CODES = {
    "properties.read",
    "inventory.read",
    "bookings.read",
}
_OPERATIONAL_ROLE_DEFINITIONS = {
    "housekeeping_staff": (
        "Housekeeping Staff",
        ("housekeeping.task.update",),
    ),
    "housekeeping_manager": (
        "Housekeeping Manager",
        (
            "properties.read",
            "housekeeping.read",
            "housekeeping.manage",
            "housekeeping.task.update",
        ),
    ),
    "maintenance_staff": (
        "Maintenance Staff",
        ("maintenance.task.update",),
    ),
    "maintenance_manager": (
        "Maintenance Manager",
        (
            "properties.read",
            "maintenance.read",
            "maintenance.manage",
            "maintenance.task.update",
        ),
    ),
}
_ASSIGNABLE_ROLE_CODES = {"tenant_staff", *_OPERATIONAL_ROLE_DEFINITIONS}


class TenantSlugAlreadyExists(Exception):
    pass


class OwnerAccountUnavailable(Exception):
    pass


class OwnerEmailAlreadyExists(Exception):
    pass


class MembershipAlreadyExists(Exception):
    pass


class StaffAccountAlreadyExists(Exception):
    pass


class TenantStaffRoleUnavailable(Exception):
    pass


class TenantRoleUnavailable(Exception):
    pass


class TenantMemberUnavailable(Exception):
    pass


class TenantOwnerRoleProtected(Exception):
    pass


@dataclass(frozen=True)
class TenantProvisioningResult:
    tenant_id: UUID
    tenant_slug: str
    company_id: UUID
    owner_user_id: UUID


@dataclass(frozen=True)
class TenantMember:
    membership_id: UUID
    user_id: UUID
    email: str
    display_name: str
    status: str
    role_code: str | None


def _constraint_name(error: IntegrityError) -> str | None:
    original = error.orig
    diagnostic = getattr(original, "diag", None)
    return getattr(diagnostic, "constraint_name", None) or getattr(
        original, "constraint_name", None
    )


async def provision_tenant(
    session: AsyncSession,
    *,
    platform_user_id: UUID,
    tenant_slug: str,
    legal_name: str,
    display_name: str,
    owner_email: str,
    owner_display_name: str,
    temporary_password: str,
    reason: str,
    request_id: str | None,
) -> TenantProvisioningResult:
    tenant_id = uuid4()
    try:
        async with audited_platform_provisioning_transaction(
            session,
            user_id=platform_user_id,
            tenant_id=tenant_id,
            reason=reason,
            request_id=request_id,
        ):
            owner = User(
                normalized_email=owner_email,
                display_name=owner_display_name,
                password_hash=hash_password(temporary_password),
                must_change_password=True,
            )
            session.add(owner)
            await session.flush()

            tenant = Tenant(
                id=tenant_id,
                slug=tenant_slug,
                created_by_user_id=platform_user_id,
                updated_by_user_id=platform_user_id,
            )
            session.add(tenant)
            await session.flush()

            company = Company(
                tenant_id=tenant_id,
                legal_name=legal_name,
                display_name=display_name,
                created_by_user_id=platform_user_id,
                updated_by_user_id=platform_user_id,
            )
            session.add(company)
            await session.flush()

            membership = UserMembership(
                tenant_id=tenant_id,
                company_id=company.id,
                user_id=owner.id,
                status="active",
                joined_at=datetime.now(UTC),
                invited_by_user_id=platform_user_id,
                created_by_user_id=platform_user_id,
                updated_by_user_id=platform_user_id,
            )
            session.add(membership)
            await session.flush()

            permissions = list(
                await session.scalars(select(Permission).where(Permission.module != "platform"))
            )
            permission_ids = {permission.code: permission.id for permission in permissions}
            required_permission_codes = _STAFF_PERMISSION_CODES | {
                permission_code
                for _, permission_codes in _OPERATIONAL_ROLE_DEFINITIONS.values()
                for permission_code in permission_codes
            }
            if not required_permission_codes.issubset(permission_ids):
                raise TenantStaffRoleUnavailable

            owner_role = Role(
                tenant_id=tenant_id,
                code="tenant_owner",
                name="Tenant Owner",
                scope="tenant",
                is_system=True,
                created_by_user_id=platform_user_id,
                updated_by_user_id=platform_user_id,
            )
            staff_role = Role(
                tenant_id=tenant_id,
                code="tenant_staff",
                name="Tenant Staff",
                scope="tenant",
                is_system=True,
                created_by_user_id=platform_user_id,
                updated_by_user_id=platform_user_id,
            )
            operational_roles = {
                code: Role(
                    tenant_id=tenant_id,
                    code=code,
                    name=name,
                    scope="tenant",
                    is_system=True,
                    created_by_user_id=platform_user_id,
                    updated_by_user_id=platform_user_id,
                )
                for code, (name, _) in _OPERATIONAL_ROLE_DEFINITIONS.items()
            }
            session.add_all([owner_role, staff_role, *operational_roles.values()])
            await session.flush()

            session.add_all(
                [
                    RolePermission(
                        tenant_id=tenant_id,
                        role_id=owner_role.id,
                        permission_id=permission.id,
                        created_by_user_id=platform_user_id,
                        updated_by_user_id=platform_user_id,
                    )
                    for permission in permissions
                ]
                + [
                    RolePermission(
                        tenant_id=tenant_id,
                        role_id=staff_role.id,
                        permission_id=permission_ids[code],
                        created_by_user_id=platform_user_id,
                        updated_by_user_id=platform_user_id,
                    )
                    for code in sorted(_STAFF_PERMISSION_CODES)
                ]
                + [
                    RolePermission(
                        tenant_id=tenant_id,
                        role_id=role.id,
                        permission_id=permission_ids[permission_code],
                        created_by_user_id=platform_user_id,
                        updated_by_user_id=platform_user_id,
                    )
                    for code, role in operational_roles.items()
                    for permission_code in _OPERATIONAL_ROLE_DEFINITIONS[code][1]
                ]
                + [
                    UserRole(
                        tenant_id=tenant_id,
                        user_id=owner.id,
                        role_id=owner_role.id,
                        created_by_user_id=platform_user_id,
                        updated_by_user_id=platform_user_id,
                    )
                ]
            )
            session.add(
                AuditLog(
                    tenant_id=tenant_id,
                    actor_user_id=platform_user_id,
                    action="tenant.provisioned",
                    entity_type="tenant",
                    entity_id=tenant_id,
                    request_id=request_id,
                    reason=reason,
                    details={"owner_user_id": str(owner.id)},
                    created_by_user_id=platform_user_id,
                    updated_by_user_id=platform_user_id,
                )
            )
            await session.flush()
            return TenantProvisioningResult(
                tenant_id=tenant.id,
                tenant_slug=tenant.slug,
                company_id=company.id,
                owner_user_id=owner.id,
            )
    except IntegrityError as exc:
        constraint_name = _constraint_name(exc)
        if constraint_name == "uq_tenants_slug":
            raise TenantSlugAlreadyExists from exc
        if constraint_name == "uq_users_normalized_email":
            raise OwnerEmailAlreadyExists from exc
        raise


async def list_tenant_members(database: TenantDatabase) -> list[TenantMember]:
    result = await database.session.execute(
        select(
            UserMembership.id,
            User.id,
            User.normalized_email,
            User.display_name,
            UserMembership.status,
            Role.code,
        )
        .join(User, User.id == UserMembership.user_id)
        .outerjoin(
            UserRole,
            (UserRole.tenant_id == UserMembership.tenant_id)
            & (UserRole.user_id == UserMembership.user_id),
        )
        .outerjoin(
            Role,
            (Role.tenant_id == UserRole.tenant_id) & (Role.id == UserRole.role_id),
        )
        .where(UserMembership.tenant_id == database.context.tenant_id)
        .order_by(User.normalized_email, Role.code)
    )
    return [
        TenantMember(
            membership_id=membership_id,
            user_id=user_id,
            email=email,
            display_name=display_name,
            status=status,
            role_code=role_code,
        )
        for membership_id, user_id, email, display_name, status, role_code in result
    ]


async def add_tenant_member(
    database: TenantDatabase,
    *,
    email: str,
    role_code: str = "tenant_staff",
    request_id: str | None,
) -> TenantMember:
    if database.context.company_id is None:
        raise TenantStaffRoleUnavailable

    user = await database.session.scalar(
        select(User).where(User.normalized_email == email, User.status == "active")
    )
    if user is None or user.password_hash is None:
        raise OwnerAccountUnavailable

    existing_membership = await database.session.scalar(
        select(UserMembership.id).where(
            UserMembership.tenant_id == database.context.tenant_id,
            UserMembership.user_id == user.id,
        )
    )
    if existing_membership is not None:
        raise MembershipAlreadyExists

    if role_code not in _ASSIGNABLE_ROLE_CODES:
        raise TenantRoleUnavailable

    staff_role = await database.session.scalar(
        select(Role).where(
            Role.tenant_id == database.context.tenant_id,
            Role.code == role_code,
            Role.is_system.is_(True),
        )
    )
    if staff_role is None:
        raise TenantRoleUnavailable

    membership = UserMembership(
        tenant_id=database.context.tenant_id,
        company_id=database.context.company_id,
        user_id=user.id,
        status="active",
        joined_at=datetime.now(UTC),
        invited_by_user_id=database.context.user_id,
        created_by_user_id=database.context.user_id,
        updated_by_user_id=database.context.user_id,
    )
    try:
        async with database.session.begin_nested():
            database.session.add(membership)
            await database.session.flush()
            database.session.add(
                UserRole(
                    tenant_id=database.context.tenant_id,
                    user_id=user.id,
                    role_id=staff_role.id,
                    created_by_user_id=database.context.user_id,
                    updated_by_user_id=database.context.user_id,
                )
            )
            database.session.add(
                AuditLog(
                    tenant_id=database.context.tenant_id,
                    actor_user_id=database.context.user_id,
                    action="tenant.membership_added",
                    entity_type="user_membership",
                    entity_id=membership.id,
                    request_id=request_id,
                    details={"user_id": str(user.id), "role_code": role_code},
                    created_by_user_id=database.context.user_id,
                    updated_by_user_id=database.context.user_id,
                )
            )
            await database.session.flush()
    except IntegrityError as exc:
        if _constraint_name(exc) == "uq_user_memberships_tenant_user":
            raise MembershipAlreadyExists from exc
        raise

    return TenantMember(
        membership_id=membership.id,
        user_id=user.id,
        email=user.normalized_email,
        display_name=user.display_name,
        status=membership.status,
        role_code=staff_role.code,
    )


async def create_tenant_staff_account(
    database: TenantDatabase,
    *,
    display_name: str,
    email: str,
    temporary_password: str,
    role_code: str = "tenant_staff",
    request_id: str | None,
) -> TenantMember:
    if database.context.company_id is None:
        raise TenantStaffRoleUnavailable

    existing_user_id = await database.session.scalar(
        select(User.id).where(User.normalized_email == email)
    )
    if existing_user_id is not None:
        raise StaffAccountAlreadyExists

    if role_code not in _ASSIGNABLE_ROLE_CODES:
        raise TenantRoleUnavailable

    staff_role = await database.session.scalar(
        select(Role).where(
            Role.tenant_id == database.context.tenant_id,
            Role.code == role_code,
            Role.is_system.is_(True),
        )
    )
    if staff_role is None:
        raise TenantRoleUnavailable

    user = User(
        id=uuid4(),
        normalized_email=email,
        display_name=display_name,
        password_hash=hash_password(temporary_password),
        must_change_password=True,
    )
    membership = UserMembership(
        tenant_id=database.context.tenant_id,
        company_id=database.context.company_id,
        user_id=user.id,
        status="active",
        joined_at=datetime.now(UTC),
        invited_by_user_id=database.context.user_id,
        created_by_user_id=database.context.user_id,
        updated_by_user_id=database.context.user_id,
    )
    try:
        async with database.session.begin_nested():
            database.session.add(user)
            await database.session.flush()
            database.session.add(membership)
            await database.session.flush()
            database.session.add(
                UserRole(
                    tenant_id=database.context.tenant_id,
                    user_id=user.id,
                    role_id=staff_role.id,
                    created_by_user_id=database.context.user_id,
                    updated_by_user_id=database.context.user_id,
                )
            )
            database.session.add(
                AuditLog(
                    tenant_id=database.context.tenant_id,
                    actor_user_id=database.context.user_id,
                    action="tenant.staff_account_created",
                    entity_type="user_membership",
                    entity_id=membership.id,
                    request_id=request_id,
                    details={"user_id": str(user.id), "role_code": staff_role.code},
                    created_by_user_id=database.context.user_id,
                    updated_by_user_id=database.context.user_id,
                )
            )
            await database.session.flush()
    except IntegrityError as exc:
        if _constraint_name(exc) == "uq_users_normalized_email":
            raise StaffAccountAlreadyExists from exc
        if _constraint_name(exc) == "uq_user_memberships_tenant_user":
            raise MembershipAlreadyExists from exc
        raise

    return TenantMember(
        membership_id=membership.id,
        user_id=user.id,
        email=user.normalized_email,
        display_name=user.display_name,
        status=membership.status,
        role_code=staff_role.code,
    )


async def assign_tenant_member_role(
    database: TenantDatabase,
    *,
    user_id: UUID,
    role_code: str,
    request_id: str | None,
) -> TenantMember:
    if role_code not in _ASSIGNABLE_ROLE_CODES:
        raise TenantRoleUnavailable

    membership = await database.session.scalar(
        select(UserMembership).where(
            UserMembership.tenant_id == database.context.tenant_id,
            UserMembership.user_id == user_id,
            UserMembership.status == "active",
        ).with_for_update()
    )
    user = await database.session.scalar(select(User).where(User.id == user_id))
    if membership is None or user is None:
        raise TenantMemberUnavailable

    current_roles = list(
        await database.session.execute(
            select(Role.id, Role.code)
            .join(
                UserRole,
                (UserRole.tenant_id == Role.tenant_id) & (UserRole.role_id == Role.id),
            )
            .where(
                UserRole.tenant_id == database.context.tenant_id,
                UserRole.user_id == user_id,
            )
            .with_for_update()
        )
    )
    if any(code == "tenant_owner" for _, code in current_roles):
        raise TenantOwnerRoleProtected

    role = await database.session.scalar(
        select(Role).where(
            Role.tenant_id == database.context.tenant_id,
            Role.code == role_code,
            Role.is_system.is_(True),
        )
    )
    if role is None:
        raise TenantRoleUnavailable
    if len(current_roles) == 1 and current_roles[0][1] == role_code:
        return TenantMember(
            membership_id=membership.id,
            user_id=user.id,
            email=user.normalized_email,
            display_name=user.display_name,
            status=membership.status,
            role_code=role_code,
        )

    old_role_codes = sorted(code for _, code in current_roles)
    async with database.session.begin_nested():
        await database.session.execute(
            delete(UserRole).where(
                UserRole.tenant_id == database.context.tenant_id,
                UserRole.user_id == user_id,
            )
        )
        database.session.add(
            UserRole(
                tenant_id=database.context.tenant_id,
                user_id=user_id,
                role_id=role.id,
                created_by_user_id=database.context.user_id,
                updated_by_user_id=database.context.user_id,
            )
        )
        database.session.add(
            AuditLog(
                tenant_id=database.context.tenant_id,
                actor_user_id=database.context.user_id,
                action="tenant.member_role_changed",
                entity_type="user_membership",
                entity_id=membership.id,
                request_id=request_id,
                details={
                    "user_id": str(user_id),
                    "old_role_codes": old_role_codes,
                    "new_role_code": role_code,
                },
                created_by_user_id=database.context.user_id,
                updated_by_user_id=database.context.user_id,
            )
        )
        await database.session.flush()

    return TenantMember(
        membership_id=membership.id,
        user_id=user.id,
        email=user.normalized_email,
        display_name=user.display_name,
        status=membership.status,
        role_code=role.code,
    )
