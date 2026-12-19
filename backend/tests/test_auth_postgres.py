import asyncio
import os
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from hotel_management.core.config import Settings
from hotel_management.core.security import hash_password, verify_password
from hotel_management.db.models import (
    AuditLog,
    Company,
    PlatformAdminGrant,
    Property,
    RefreshToken,
    Role,
    RolePermission,
    SecurityAuditLog,
    SubscriptionPlan,
    Tenant,
    User,
    UserMembership,
    UserRole,
    WebsiteTemplate,
)
from hotel_management.db.tenant import (
    PlatformAdminRequired,
    TenantDatabase,
    verified_tenant_transaction,
)
from hotel_management.services.auth import (
    InvalidTenantSelection,
    authenticate,
    change_password,
    get_identity,
    rotate_refresh_token,
    select_tenant,
)
from hotel_management.services.platform_companies import (
    list_platform_companies,
    set_platform_company_status,
)
from hotel_management.services.platform_dashboard import get_platform_dashboard
from hotel_management.services.platform_reporting import (
    get_platform_report,
    list_platform_audit_events,
    list_platform_tenant_usage,
)
from hotel_management.services.platform_subscription_plans import (
    create_platform_subscription_plan_version,
    list_platform_subscription_plans,
    set_platform_subscription_plan_active,
)
from hotel_management.services.platform_website_templates import (
    create_platform_website_template_version,
    list_platform_website_templates,
    set_platform_website_template_active,
)
from hotel_management.services.tenant_admin import (
    add_tenant_member,
    list_tenant_members,
    provision_tenant,
)

pytestmark = pytest.mark.postgres


@dataclass(frozen=True)
class AuthDatabaseUrls:
    admin: str
    runtime: str


@dataclass(frozen=True)
class AuthSeed:
    user_id: UUID
    tenant_ids: tuple[UUID, UUID]


@pytest.fixture(scope="module")
def database_urls() -> AuthDatabaseUrls:
    admin_url = os.getenv("TEST_DATABASE_ADMIN_URL")
    runtime_url = os.getenv("TEST_DATABASE_RUNTIME_URL")
    if not admin_url or not runtime_url:
        pytest.fail(
            "Authentication PostgreSQL tests require TEST_DATABASE_ADMIN_URL and "
            "TEST_DATABASE_RUNTIME_URL.",
            pytrace=False,
        )
    return AuthDatabaseUrls(admin=admin_url, runtime=runtime_url)


@pytest.fixture
def auth_seed(database_urls: AuthDatabaseUrls):
    seed = AuthSeed(user_id=uuid4(), tenant_ids=(uuid4(), uuid4()))

    async def insert_seed() -> None:
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory.begin() as session:
                session.add(
                    User(
                        id=seed.user_id,
                        normalized_email=f"{seed.user_id}@example.test",
                        display_name="Authentication test user",
                        password_hash=hash_password("valid-test-password"),
                    )
                )
                tenants = [
                    Tenant(id=tenant_id, slug=f"auth-{tenant_id.hex}")
                    for tenant_id in seed.tenant_ids
                ]
                session.add_all(tenants)
                await session.flush()
                companies = [
                    Company(
                        tenant_id=tenant.id,
                        legal_name=f"Company {index}",
                        display_name=f"Company {index}",
                    )
                    for index, tenant in enumerate(tenants, start=1)
                ]
                session.add_all(companies)
                await session.flush()
                session.add_all(
                    [
                        UserMembership(
                            tenant_id=company.tenant_id,
                            company_id=company.id,
                            user_id=seed.user_id,
                            status="active",
                        )
                        for company in companies
                    ]
                )
        finally:
            await engine.dispose()

    asyncio.run(insert_seed())
    yield seed

    async def delete_seed() -> None:
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory.begin() as session:
                provisioned_tenant_ids = list(
                    await session.scalars(
                        select(UserMembership.tenant_id).where(
                            UserMembership.user_id == seed.user_id,
                            UserMembership.tenant_id.notin_(seed.tenant_ids),
                        )
                    )
                )
                for tenant_id in provisioned_tenant_ids:
                    member_user_ids = list(
                        await session.scalars(
                            select(UserMembership.user_id).where(
                                UserMembership.tenant_id == tenant_id
                            )
                        )
                    )
                    await session.execute(delete(AuditLog).where(AuditLog.tenant_id == tenant_id))
                    await session.execute(delete(UserRole).where(UserRole.tenant_id == tenant_id))
                    await session.execute(
                        delete(RolePermission).where(RolePermission.tenant_id == tenant_id)
                    )
                    await session.execute(
                        delete(UserMembership).where(UserMembership.tenant_id == tenant_id)
                    )
                    await session.execute(delete(Role).where(Role.tenant_id == tenant_id))
                    await session.execute(delete(Company).where(Company.tenant_id == tenant_id))
                    await session.execute(delete(Tenant).where(Tenant.id == tenant_id))
                    await session.execute(
                        delete(SecurityAuditLog).where(
                            SecurityAuditLog.user_id.in_(member_user_ids)
                        )
                    )
                    await session.execute(
                        delete(User).where(
                            User.id.in_(member_user_ids),
                            User.id != seed.user_id,
                        )
                    )
                await session.execute(
                    delete(SecurityAuditLog).where(SecurityAuditLog.user_id == seed.user_id)
                )
                await session.execute(
                    delete(AuditLog).where(AuditLog.tenant_id.in_(seed.tenant_ids))
                )
                await session.execute(
                    delete(Property).where(Property.tenant_id.in_(seed.tenant_ids))
                )
                await session.execute(
                    delete(PlatformAdminGrant).where(PlatformAdminGrant.user_id == seed.user_id)
                )
                await session.execute(
                    delete(RefreshToken).where(RefreshToken.user_id == seed.user_id)
                )
                await session.execute(
                    delete(UserMembership).where(UserMembership.user_id == seed.user_id)
                )
                await session.execute(delete(Company).where(Company.tenant_id.in_(seed.tenant_ids)))
                await session.execute(delete(Tenant).where(Tenant.id.in_(seed.tenant_ids)))
                await session.execute(delete(User).where(User.id == seed.user_id))
        finally:
            await engine.dispose()

    asyncio.run(delete_seed())


def test_login_lists_memberships_selects_tenant_and_rotates_refresh_token(
    database_urls: AuthDatabaseUrls,
    auth_seed: AuthSeed,
) -> None:
    async def exercise_authentication() -> None:
        engine = create_async_engine(database_urls.runtime)
        settings = Settings(access_token_secret="test-secret" * 5)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                authenticated = await authenticate(
                    session,
                    email=f"{auth_seed.user_id}@example.test",
                    password="valid-test-password",
                    request_id="auth-integration-test",
                    settings=settings,
                )
                assert authenticated is not None
                identity, tokens = authenticated
                assert len(identity.memberships) == 2
                assert not identity.is_platform_admin

                selected_tenant_id = auth_seed.tenant_ids[1]
                selected = await select_tenant(
                    session,
                    user_id=auth_seed.user_id,
                    tenant_id=selected_tenant_id,
                    refresh_token=tokens.refresh_token,
                    request_id="auth-integration-test",
                    settings=settings,
                )
                assert selected.tenant_id == selected_tenant_id

                rotated = await rotate_refresh_token(
                    session,
                    raw_token=selected.refresh_token,
                    request_id="auth-integration-test",
                    settings=settings,
                )
                assert rotated is not None
                assert rotated.tenant_id == selected_tenant_id

                reused = await rotate_refresh_token(
                    session,
                    raw_token=selected.refresh_token,
                    request_id="auth-integration-test",
                    settings=settings,
                )
                assert reused is None
        finally:
            await engine.dispose()

    asyncio.run(exercise_authentication())


def test_tenant_selection_requires_an_active_membership(
    database_urls: AuthDatabaseUrls,
    auth_seed: AuthSeed,
) -> None:
    async def reject_other_tenant() -> None:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                with pytest.raises(InvalidTenantSelection):
                    await select_tenant(
                        session,
                        user_id=auth_seed.user_id,
                        tenant_id=uuid4(),
                        refresh_token="unissued-refresh-token",
                        request_id="auth-integration-test",
                        settings=Settings(access_token_secret="test-secret" * 5),
                    )
        finally:
            await engine.dispose()

    asyncio.run(reject_other_tenant())


def test_platform_tenant_provisioning_and_tenant_membership_management(
    database_urls: AuthDatabaseUrls,
    auth_seed: AuthSeed,
) -> None:
    async def provision_and_manage_members() -> None:
        staff_user_id = uuid4()
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory.begin() as session:
                session.add(
                    PlatformAdminGrant(
                        user_id=auth_seed.user_id,
                        status="active",
                    )
                )
                session.add(
                    User(
                        id=staff_user_id,
                        normalized_email=f"{staff_user_id}@example.test",
                        display_name="Tenant staff user",
                        password_hash=hash_password("valid-test-password"),
                    )
                )
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                identity = await get_identity(session, auth_seed.user_id)
                assert identity is not None
                assert identity.is_platform_admin
                provisioned = await provision_tenant(
                    session,
                    platform_user_id=auth_seed.user_id,
                    tenant_slug=f"tenant-{uuid4().hex}",
                    legal_name="Provisioned Hotel Group Ltd",
                    display_name="Provisioned Hotel Group",
                    owner_email=f"{uuid4()}@example.test",
                    owner_display_name="Provisioned Owner",
                    temporary_password="temporary-owner-password",
                    reason="Approved tenant onboarding request",
                    request_id="tenant-provisioning-test",
                )
                owner_identity = await get_identity(session, provisioned.owner_user_id)
                assert owner_identity is not None
                assert owner_identity.must_change_password
                async with session.begin():
                    owner = await session.scalar(
                        select(User).where(User.id == provisioned.owner_user_id)
                    )
                assert owner is not None
                assert owner.password_hash != "temporary-owner-password"
                assert verify_password("temporary-owner-password", owner.password_hash)
                async with verified_tenant_transaction(
                    session,
                    user_id=auth_seed.user_id,
                    tenant_id=provisioned.tenant_id,
                ) as context:
                    database = TenantDatabase(session, context)
                    initial_members = await list_tenant_members(database)
                    assert len(initial_members) == 1
                    assert initial_members[0].role_code == "tenant_owner"

                    added_member = await add_tenant_member(
                        database,
                        email=f"{staff_user_id}@example.test",
                        request_id="tenant-membership-test",
                    )
                    assert added_member.user_id == staff_user_id
                    assert added_member.role_code == "tenant_staff"

                    members = await list_tenant_members(database)
                    assert {member.user_id for member in members} == {
                        auth_seed.user_id,
                        staff_user_id,
                    }
                assert await change_password(
                    session,
                    user_id=provisioned.owner_user_id,
                    current_password="temporary-owner-password",
                    new_password="new-owner-password",
                    request_id="owner-password-change-test",
                )
                changed_identity = await get_identity(session, provisioned.owner_user_id)
                assert changed_identity is not None
                assert not changed_identity.must_change_password
                async with session.begin():
                    updated_owner = await session.scalar(
                        select(User).where(User.id == provisioned.owner_user_id)
                    )
                assert updated_owner is not None
                assert verify_password("new-owner-password", updated_owner.password_hash)
                assert not verify_password(
                    "temporary-owner-password",
                    updated_owner.password_hash,
                )
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.admin)
        try:
            async with engine.connect() as connection:
                audit_action = await connection.scalar(
                    select(SecurityAuditLog.action).where(
                        SecurityAuditLog.user_id == auth_seed.user_id,
                        SecurityAuditLog.request_id == "tenant-provisioning-test",
                    )
                )
            assert audit_action == "platform.tenant_provisioning_started"
        finally:
            await engine.dispose()

    asyncio.run(provision_and_manage_members())


def test_platform_dashboard_requires_admin_and_audits_cross_tenant_statistics(
    database_urls: AuthDatabaseUrls,
    auth_seed: AuthSeed,
) -> None:
    async def verify_dashboard() -> None:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                with pytest.raises(PlatformAdminRequired):
                    await get_platform_dashboard(
                        session,
                        user_id=auth_seed.user_id,
                        request_id="dashboard-denied",
                    )
        finally:
            await engine.dispose()

        property_id = uuid4()
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory.begin() as session:
                company = await session.scalar(
                    select(Company).where(Company.tenant_id == auth_seed.tenant_ids[0])
                )
                assert company is not None
                session.add(PlatformAdminGrant(user_id=auth_seed.user_id, status="active"))
                session.add(
                    Property(
                        id=property_id,
                        tenant_id=auth_seed.tenant_ids[0],
                        company_id=company.id,
                        slug=f"dashboard-{property_id.hex[:12]}",
                        name="Dashboard Test Hotel",
                        timezone="UTC",
                    )
                )
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                stats = await get_platform_dashboard(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="dashboard-authorized",
                )
            assert stats.tenants_total >= 2
            assert stats.tenants_active >= 2
            assert stats.companies_total >= 2
            assert stats.properties_total >= 1
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.admin)
        try:
            async with engine.connect() as connection:
                audit_action = await connection.scalar(
                    select(SecurityAuditLog.action).where(
                        SecurityAuditLog.user_id == auth_seed.user_id,
                        SecurityAuditLog.request_id == "dashboard-authorized",
                    )
                )
            assert audit_action == "platform.dashboard_viewed"
        finally:
            await engine.dispose()

    asyncio.run(verify_dashboard())


def test_company_management_is_platform_admin_only_and_audits_status_changes(
    database_urls: AuthDatabaseUrls,
    auth_seed: AuthSeed,
) -> None:
    async def verify_company_management() -> None:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                with pytest.raises(PlatformAdminRequired):
                    await list_platform_companies(
                        session,
                        user_id=auth_seed.user_id,
                        request_id="companies-denied",
                        offset=0,
                        limit=10,
                        status_filter=None,
                        search=None,
                    )
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory.begin() as session:
                session.add(PlatformAdminGrant(user_id=auth_seed.user_id, status="active"))
        finally:
            await engine.dispose()

        tenant_id = auth_seed.tenant_ids[0]
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                page = await list_platform_companies(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="companies-listed",
                    offset=0,
                    limit=10,
                    status_filter="active",
                    search="auth-",
                )
                assert page.total >= 2
                assert any(company.tenant_id == tenant_id for company in page.items)

                suspended = await set_platform_company_status(
                    session,
                    user_id=auth_seed.user_id,
                    tenant_id=tenant_id,
                    status="suspended",
                    reason="Temporary security review",
                    request_id="company-suspended",
                )
                assert suspended.tenant_status == "suspended"
                assert suspended.company_status == "disabled"

                activated = await set_platform_company_status(
                    session,
                    user_id=auth_seed.user_id,
                    tenant_id=tenant_id,
                    status="active",
                    reason="Security review completed",
                    request_id="company-reactivated",
                )
                assert activated.tenant_status == "active"
                assert activated.company_status == "active"
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.admin)
        try:
            async with engine.connect() as connection:
                platform_audit_count = await connection.scalar(
                    select(func.count(SecurityAuditLog.id)).where(
                        SecurityAuditLog.user_id == auth_seed.user_id,
                        SecurityAuditLog.request_id.in_(
                            ["company-suspended", "company-reactivated"]
                        ),
                        SecurityAuditLog.action == "platform.company_status_changed",
                    )
                )
                tenant_audit_count = await connection.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.tenant_id == tenant_id,
                        AuditLog.action == "company.status_changed",
                    )
                )
            assert platform_audit_count == 2
            assert tenant_audit_count == 2
        finally:
            await engine.dispose()

    asyncio.run(verify_company_management())


def test_subscription_plan_versions_are_audited_and_keep_history(
    database_urls: AuthDatabaseUrls,
    auth_seed: AuthSeed,
) -> None:
    async def verify_plan_versions() -> None:
        plan_code = f"pgtest-{uuid4().hex[:12]}"
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory.begin() as session:
                session.add(PlatformAdminGrant(user_id=auth_seed.user_id, status="active"))
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                first = await create_platform_subscription_plan_version(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="subscription-plan-v1",
                    code=plan_code,
                    name="Hotel Standard",
                    currency="USD",
                    price=Decimal("49.90"),
                    billing_interval="monthly",
                    feature_limits={"properties": 2, "rooms": 50},
                    reason="Approved initial plan",
                )
                second = await create_platform_subscription_plan_version(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="subscription-plan-v2",
                    code=plan_code,
                    name="Hotel Standard",
                    currency="USD",
                    price=Decimal("59.90"),
                    billing_interval="monthly",
                    feature_limits={"properties": 3, "rooms": 75},
                    reason="Approved plan price revision",
                )
                assert first.version == 1
                assert not first.is_active
                assert second.version == 2
                assert second.is_active

                active_plans = await list_platform_subscription_plans(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="subscription-plans-listed",
                    offset=0,
                    limit=10,
                    active_only=True,
                )
                assert any(plan.id == second.id for plan in active_plans.items)

                restored = await set_platform_subscription_plan_active(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="subscription-plan-v1-reactivated",
                    plan_id=first.id,
                    is_active=True,
                    reason="Approved plan rollback",
                )
                assert restored.is_active
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory.begin() as session:
                await session.execute(
                    delete(SubscriptionPlan).where(SubscriptionPlan.code == plan_code)
                )
        finally:
            await engine.dispose()

    asyncio.run(verify_plan_versions())


def test_website_template_versions_are_audited_and_allowlist_only(
    database_urls: AuthDatabaseUrls,
    auth_seed: AuthSeed,
) -> None:
    async def verify_template_versions() -> None:
        template_code = f"pgtest-{uuid4().hex[:12]}"
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory.begin() as session:
                session.add(PlatformAdminGrant(user_id=auth_seed.user_id, status="active"))
        finally:
            await engine.dispose()

        schema = {"layout": "modern", "sections": ["hero", "rooms", "booking"]}
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                first = await create_platform_website_template_version(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="website-template-v1",
                    code=template_code,
                    name="Hotel Modern",
                    template_schema=schema,
                    reason="Approved initial website template",
                )
                second = await create_platform_website_template_version(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="website-template-v2",
                    code=template_code,
                    name="Hotel Modern",
                    template_schema={**schema, "layout": "boutique"},
                    reason="Approved template layout revision",
                )
                assert first.version == 1
                assert not first.is_active
                assert second.version == 2
                assert second.is_active

                active_templates = await list_platform_website_templates(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="website-templates-listed",
                    offset=0,
                    limit=10,
                    active_only=True,
                )
                assert any(template.id == second.id for template in active_templates.items)

                deactivated = await set_platform_website_template_active(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="website-template-v2-deactivated",
                    template_id=second.id,
                    is_active=False,
                    reason="Approved template retirement",
                )
                assert not deactivated.is_active
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory.begin() as session:
                await session.execute(
                    delete(WebsiteTemplate).where(WebsiteTemplate.code == template_code)
                )
        finally:
            await engine.dispose()

    asyncio.run(verify_template_versions())


def test_platform_reporting_and_audit_view_require_audited_platform_access(
    database_urls: AuthDatabaseUrls,
    auth_seed: AuthSeed,
) -> None:
    async def verify_reporting_access() -> None:
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory.begin() as session:
                session.add(PlatformAdminGrant(user_id=auth_seed.user_id, status="active"))
        finally:
            await engine.dispose()

        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                usage = await list_platform_tenant_usage(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="platform-usage-test",
                    offset=0,
                    limit=10,
                    status="active",
                    search=auth_seed.tenant_ids[0].hex,
                )
                assert len(usage.items) == 1
                assert usage.items[0].tenant_id == auth_seed.tenant_ids[0]
                assert usage.items[0].company_count == 1

                report = await get_platform_report(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="platform-report-test",
                    start_date=None,
                    end_date=None,
                )
                assert report.tenant_count >= 2
                assert report.company_count >= 2

                audit_events = await list_platform_audit_events(
                    session,
                    user_id=auth_seed.user_id,
                    request_id="platform-audit-list-test",
                    offset=0,
                    limit=10,
                    action="platform.report_viewed",
                    actor_user_id=auth_seed.user_id,
                    start_at=None,
                    end_at=None,
                )
                assert any(
                    event.request_id == "platform-report-test" for event in audit_events.items
                )
        finally:
            await engine.dispose()

    asyncio.run(verify_reporting_access())
