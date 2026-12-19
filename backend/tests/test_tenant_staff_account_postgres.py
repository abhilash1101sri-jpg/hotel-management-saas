import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from hotel_management.core.security import verify_password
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
from hotel_management.db.tenant import TenantDatabase, verified_tenant_transaction
from hotel_management.services.tenant_admin import (
    StaffAccountAlreadyExists,
    create_tenant_staff_account,
)

pytestmark = pytest.mark.postgres


def test_staff_account_creation_is_hashed_audited_and_tenant_scoped() -> None:
    admin_url = os.getenv("TEST_DATABASE_ADMIN_URL")
    runtime_url = os.getenv("TEST_DATABASE_RUNTIME_URL")
    if not admin_url or not runtime_url:
        pytest.fail(
            "PostgreSQL staff-account tests require TEST_DATABASE_ADMIN_URL and "
            "TEST_DATABASE_RUNTIME_URL. These tests never use SQLite.",
            pytrace=False,
        )

    tenant_a_id, company_a_id, actor_a_id = uuid4(), uuid4(), uuid4()
    tenant_b_id, company_b_id, actor_b_id = uuid4(), uuid4(), uuid4()
    role_a_id, role_b_id, staff_role_id = uuid4(), uuid4(), uuid4()
    email = f"staff-{uuid4().hex}@example.test"
    temporary_password = "temporary-password-123"

    async def seed_database() -> None:
        engine = create_async_engine(admin_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory.begin() as session:
                membership_permission = await session.scalar(
                    select(Permission).where(Permission.code == "tenant.memberships.manage")
                )
                assert membership_permission is not None
                session.add_all(
                    [
                        User(
                            id=actor_a_id,
                            normalized_email=f"{actor_a_id}@example.test",
                            display_name="Tenant A owner",
                        ),
                        User(
                            id=actor_b_id,
                            normalized_email=f"{actor_b_id}@example.test",
                            display_name="Tenant B owner",
                        ),
                        Tenant(id=tenant_a_id, slug=f"a-{tenant_a_id.hex}"),
                        Tenant(id=tenant_b_id, slug=f"b-{tenant_b_id.hex}"),
                    ]
                )
                await session.flush()
                session.add_all(
                    [
                        Company(
                            id=company_a_id,
                            tenant_id=tenant_a_id,
                            legal_name="Tenant A Ltd",
                            display_name="Tenant A",
                        ),
                        Company(
                            id=company_b_id,
                            tenant_id=tenant_b_id,
                            legal_name="Tenant B Ltd",
                            display_name="Tenant B",
                        ),
                        Role(
                            id=role_a_id,
                            tenant_id=tenant_a_id,
                            code="tenant_owner",
                            name="Tenant A Owner",
                        ),
                        Role(
                            id=role_b_id,
                            tenant_id=tenant_b_id,
                            code="tenant_owner",
                            name="Tenant B Owner",
                        ),
                        Role(
                            id=staff_role_id,
                            tenant_id=tenant_a_id,
                            code="tenant_staff",
                            name="Tenant Staff",
                            is_system=True,
                        ),
                    ]
                )
                await session.flush()
                session.add_all(
                    [
                        UserMembership(
                            tenant_id=tenant_a_id,
                            company_id=company_a_id,
                            user_id=actor_a_id,
                            status="active",
                        ),
                        UserMembership(
                            tenant_id=tenant_b_id,
                            company_id=company_b_id,
                            user_id=actor_b_id,
                            status="active",
                        ),
                        RolePermission(
                            tenant_id=tenant_a_id,
                            role_id=role_a_id,
                            permission_id=membership_permission.id,
                        ),
                        RolePermission(
                            tenant_id=tenant_b_id,
                            role_id=role_b_id,
                            permission_id=membership_permission.id,
                        ),
                        UserRole(
                            tenant_id=tenant_a_id,
                            user_id=actor_a_id,
                            role_id=role_a_id,
                        ),
                        UserRole(
                            tenant_id=tenant_b_id,
                            user_id=actor_b_id,
                            role_id=role_b_id,
                        ),
                    ]
                )
        finally:
            await engine.dispose()

    async def create_and_verify() -> None:
        engine = create_async_engine(runtime_url, pool_size=1, max_overflow=0)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=actor_a_id,
                    tenant_id=tenant_a_id,
                ) as context:
                    database = TenantDatabase(session=session, context=context)
                    member = await create_tenant_staff_account(
                        database,
                        display_name="Hotel Staff",
                        email=email,
                        temporary_password=temporary_password,
                        request_id="staff-account-test",
                    )

                    with pytest.raises(StaffAccountAlreadyExists):
                        await create_tenant_staff_account(
                            database,
                            display_name="Duplicate Staff",
                            email=email,
                            temporary_password=temporary_password,
                            request_id="staff-account-test",
                        )

                    user = await session.scalar(select(User).where(User.id == member.user_id))
                    assert user is not None
                    assert user.normalized_email == email
                    assert user.email_verified_at is None
                    assert user.must_change_password is True
                    assert user.password_hash != temporary_password
                    assert verify_password(temporary_password, user.password_hash)
                    assert await session.scalar(
                        select(UserMembership.id).where(
                            UserMembership.user_id == member.user_id,
                            UserMembership.tenant_id == tenant_a_id,
                        )
                    ) == member.membership_id
                    assert await session.scalar(
                        select(UserRole.id).where(
                            UserRole.user_id == member.user_id,
                            UserRole.tenant_id == tenant_a_id,
                            UserRole.role_id == staff_role_id,
                        )
                    ) is not None
                    audit = await session.scalar(
                        select(AuditLog).where(
                            AuditLog.tenant_id == tenant_a_id,
                            AuditLog.action == "tenant.staff_account_created",
                            AuditLog.entity_id == member.membership_id,
                        )
                    )
                    assert audit is not None

            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=actor_b_id,
                    tenant_id=tenant_b_id,
                ):
                    assert await session.scalar(
                        select(UserMembership.id).where(
                            UserMembership.user_id == member.user_id,
                        )
                    ) is None
        finally:
            await engine.dispose()

    asyncio.run(seed_database())
    asyncio.run(create_and_verify())
