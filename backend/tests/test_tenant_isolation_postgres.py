import asyncio
import os
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from hotel_management.db.company_admin_repositories import CompanyAdminRepository
from hotel_management.db.models import (
    AuditLog,
    Booking,
    BookingRoom,
    Company,
    Guest,
    PlatformAdminGrant,
    Property,
    ReportJob,
    Room,
    RoomAllocation,
    RoomType,
    Tenant,
    TenantWebsite,
    User,
    UserMembership,
    WebsiteAsset,
    WebsiteTemplate,
)
from hotel_management.db.repositories import PropertyRepository, TenantScopeViolation
from hotel_management.db.tenant import (
    TenantDatabase,
    TenantMembershipRequired,
    audited_platform_tenant_transaction,
    verified_tenant_transaction,
)

pytestmark = pytest.mark.postgres


@dataclass(frozen=True)
class DatabaseUrls:
    admin: str
    runtime: str


@dataclass(frozen=True)
class TenantSeed:
    tenant_a: UUID
    tenant_b: UUID
    user_a: UUID
    user_b: UUID
    property_a: UUID
    property_b: UUID
    company_a: UUID
    report_job_b: UUID


@pytest.fixture(scope="module")
def database_urls() -> DatabaseUrls:
    admin_url = os.getenv("TEST_DATABASE_ADMIN_URL")
    runtime_url = os.getenv("TEST_DATABASE_RUNTIME_URL")
    if not admin_url or not runtime_url:
        pytest.fail(
            "PostgreSQL RLS tests require TEST_DATABASE_ADMIN_URL and "
            "TEST_DATABASE_RUNTIME_URL. These tests never use SQLite.",
            pytrace=False,
        )
    return DatabaseUrls(admin=admin_url, runtime=runtime_url)


@pytest.fixture
def tenant_seed(database_urls: DatabaseUrls) -> TenantSeed:
    seed = TenantSeed(
        tenant_a=uuid4(),
        tenant_b=uuid4(),
        user_a=uuid4(),
        user_b=uuid4(),
        property_a=uuid4(),
        property_b=uuid4(),
        company_a=uuid4(),
        report_job_b=uuid4(),
    )
    user_b = seed.user_b
    company_b = uuid4()

    async def insert_seed() -> None:
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory.begin() as session:
                session.add_all(
                    [
                        User(
                            id=seed.user_a,
                            normalized_email=f"{seed.user_a}@example.test",
                            display_name="Tenant A user",
                        ),
                        User(
                            id=user_b,
                            normalized_email=f"{user_b}@example.test",
                            display_name="Tenant B user",
                        ),
                        Tenant(id=seed.tenant_a, slug=f"a-{seed.tenant_a.hex}"),
                        Tenant(id=seed.tenant_b, slug=f"b-{seed.tenant_b.hex}"),
                    ]
                )
                await session.flush()
                session.add_all(
                    [
                        Company(
                            id=seed.company_a,
                            tenant_id=seed.tenant_a,
                            legal_name="Tenant A Ltd",
                            display_name="Tenant A",
                        ),
                        Company(
                            id=company_b,
                            tenant_id=seed.tenant_b,
                            legal_name="Tenant B Ltd",
                            display_name="Tenant B",
                        ),
                    ]
                )
                await session.flush()
                session.add_all(
                    [
                        UserMembership(
                            tenant_id=seed.tenant_a,
                            company_id=seed.company_a,
                            user_id=seed.user_a,
                            status="active",
                        ),
                        UserMembership(
                            tenant_id=seed.tenant_b,
                            company_id=company_b,
                            user_id=user_b,
                            status="active",
                        ),
                        Property(
                            id=seed.property_a,
                            tenant_id=seed.tenant_a,
                            company_id=seed.company_a,
                            slug=f"property-a-{seed.property_a.hex}",
                            name="Tenant A property",
                            timezone="UTC",
                        ),
                        Property(
                            id=seed.property_b,
                            tenant_id=seed.tenant_b,
                            company_id=company_b,
                            slug=f"property-b-{seed.property_b.hex}",
                            name="Tenant B property",
                            timezone="UTC",
                        ),
                        Guest(
                            tenant_id=seed.tenant_a,
                            first_name="Guest",
                            last_name="A",
                        ),
                        Guest(
                            tenant_id=seed.tenant_b,
                            id=uuid4(),
                            first_name="Guest",
                            last_name="B",
                        ),
                        PlatformAdminGrant(
                            user_id=seed.user_a,
                            status="active",
                        ),
                        ReportJob(
                            id=seed.report_job_b,
                            tenant_id=seed.tenant_b,
                            requester_user_id=seed.user_b,
                            report_type="bookings_daily",
                            parameters={
                                "from_date": "2026-01-01",
                                "through_date": "2026-01-02",
                            },
                            status="queued",
                        ),
                    ]
                )
        finally:
            await engine.dispose()

    asyncio.run(insert_seed())
    return seed


def test_tenant_a_cannot_read_tenant_b_property(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def read_property() -> Property | None:
        engine = create_async_engine(database_urls.runtime, pool_size=1, max_overflow=0)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ) as context:
                    repository = PropertyRepository(TenantDatabase(session, context))
                    return await repository.get(tenant_seed.property_b)
        finally:
            await engine.dispose()

    assert asyncio.run(read_property()) is None


def test_tenant_a_cannot_read_tenant_b_report_export(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def read_export() -> ReportJob | None:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ):
                    return await session.scalar(
                        select(ReportJob).where(ReportJob.id == tenant_seed.report_job_b)
                    )
        finally:
            await engine.dispose()

    assert asyncio.run(read_export()) is None


def test_tenant_scoped_repository_filters_mutations(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def mutate_property() -> tuple[bool, bool]:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ) as context:
                    repository = PropertyRepository(TenantDatabase(session, context))
                    changed = await repository.update(
                        tenant_seed.property_b,
                        {"name": "Cross-tenant mutation"},
                    )
                    deleted = await repository.delete(tenant_seed.property_b)
                    with pytest.raises(TenantScopeViolation):
                        await repository.update(
                            tenant_seed.property_a,
                            {"tenant_id": tenant_seed.tenant_b},
                        )
                    return changed, deleted
        finally:
            await engine.dispose()

    changed, deleted = asyncio.run(mutate_property())
    assert not changed
    assert not deleted


def test_tenant_a_cannot_update_tenant_b_property(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def update_property() -> int:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ):
                    result = await session.execute(
                        update(Property)
                        .where(Property.id == tenant_seed.property_b)
                        .values(name="Compromised")
                    )
                    return result.rowcount or 0
        finally:
            await engine.dispose()

    assert asyncio.run(update_property()) == 0


def test_tenant_a_cannot_delete_tenant_b_property(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def delete_property() -> int:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ):
                    result = await session.execute(
                        delete(Property).where(Property.id == tenant_seed.property_b)
                    )
                    return result.rowcount or 0
        finally:
            await engine.dispose()

    assert asyncio.run(delete_property()) == 0


def test_tenant_a_cannot_create_booking_referencing_tenant_b_guest(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def insert_with_tenant_b_guest() -> None:
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                guest_id = await session.scalar(
                    select(Guest.id).where(Guest.tenant_id == tenant_seed.tenant_b)
                )
            assert guest_id is not None
        finally:
            await engine.dispose()
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ):
                    session.add(
                        Booking(
                            tenant_id=tenant_seed.tenant_a,
                            property_id=tenant_seed.property_a,
                            guest_id=guest_id,
                            booking_code=f"cross-{uuid4().hex}",
                            check_in=date(2026, 12, 1),
                            check_out=date(2026, 12, 2),
                            total_amount=100,
                            currency="USD",
                        )
                    )
                    await session.flush()
        finally:
            await engine.dispose()

    with pytest.raises(IntegrityError) as error:
        asyncio.run(insert_with_tenant_b_guest())
    assert 'constraint "fk_bookings_tenant_guest"' in str(error.value.orig)


def test_room_allocations_enforce_room_type_and_non_overlapping_stays(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def verify_constraints() -> None:
        room_type_a_id = uuid4()
        room_type_b_id = uuid4()
        room_a_id = uuid4()
        room_b_id = uuid4()
        booking_id = uuid4()
        booking_room_ids = (uuid4(), uuid4(), uuid4())

        admin_engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(admin_engine)
            async with factory.begin() as session:
                guest_a = await session.scalar(
                    select(Guest.id).where(Guest.tenant_id == tenant_seed.tenant_a)
                )
                assert guest_a is not None
                session.add_all(
                    [
                        RoomType(
                            id=room_type_a_id,
                            tenant_id=tenant_seed.tenant_a,
                            property_id=tenant_seed.property_a,
                            code=f"TYPE-{room_type_a_id.hex}",
                            name="Tenant A room type",
                            max_occupancy=2,
                            base_occupancy=1,
                        ),
                        RoomType(
                            id=room_type_b_id,
                            tenant_id=tenant_seed.tenant_b,
                            property_id=tenant_seed.property_b,
                            code=f"TYPE-{room_type_b_id.hex}",
                            name="Tenant B room type",
                            max_occupancy=2,
                            base_occupancy=1,
                        ),
                        Room(
                            id=room_a_id,
                            tenant_id=tenant_seed.tenant_a,
                            property_id=tenant_seed.property_a,
                            room_type_id=room_type_a_id,
                            room_number=f"A-{room_a_id.hex[:8]}",
                        ),
                        Room(
                            id=room_b_id,
                            tenant_id=tenant_seed.tenant_b,
                            property_id=tenant_seed.property_b,
                            room_type_id=room_type_b_id,
                            room_number=f"B-{room_b_id.hex[:8]}",
                        ),
                        Booking(
                            id=booking_id,
                            tenant_id=tenant_seed.tenant_a,
                            property_id=tenant_seed.property_a,
                            guest_id=guest_a,
                            booking_code=f"allocation-{booking_id.hex}",
                            check_in=date(2026, 1, 1),
                            check_out=date(2026, 1, 5),
                            total_amount=Decimal("300.00"),
                            currency="USD",
                        ),
                    ]
                )
                await session.flush()
                session.add_all(
                    [
                        BookingRoom(
                            id=booking_room_id,
                            tenant_id=tenant_seed.tenant_a,
                            booking_id=booking_id,
                            property_id=tenant_seed.property_a,
                            room_type_id=room_type_a_id,
                            line_number=index,
                            adults=1,
                            currency="USD",
                            room_amount=Decimal("100.00"),
                            tax_amount=Decimal("0.00"),
                            rate_snapshot={},
                        )
                        for index, booking_room_id in enumerate(booking_room_ids, start=1)
                    ]
                )
        finally:
            await admin_engine.dispose()

        runtime_engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(runtime_engine)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ):
                    assert await session.scalar(select(Room).where(Room.id == room_b_id)) is None

                    with pytest.raises(IntegrityError):
                        async with session.begin_nested():
                            session.add(
                                RoomAllocation(
                                    tenant_id=tenant_seed.tenant_a,
                                    booking_room_id=booking_room_ids[0],
                                    property_id=tenant_seed.property_a,
                                    room_id=room_b_id,
                                    room_type_id=room_type_a_id,
                                    check_in=date(2026, 1, 1),
                                    check_out=date(2026, 1, 2),
                                    status="confirmed",
                                )
                            )
                            await session.flush()

                    session.add(
                        RoomAllocation(
                            tenant_id=tenant_seed.tenant_a,
                            booking_room_id=booking_room_ids[0],
                            property_id=tenant_seed.property_a,
                            room_id=room_a_id,
                            room_type_id=room_type_a_id,
                            check_in=date(2026, 1, 1),
                            check_out=date(2026, 1, 3),
                            status="confirmed",
                        )
                    )
                    await session.flush()
                    session.add(
                        RoomAllocation(
                            tenant_id=tenant_seed.tenant_a,
                            booking_room_id=booking_room_ids[1],
                            property_id=tenant_seed.property_a,
                            room_id=room_a_id,
                            room_type_id=room_type_a_id,
                            check_in=date(2026, 1, 3),
                            check_out=date(2026, 1, 4),
                            status="confirmed",
                        )
                    )
                    await session.flush()

                    with pytest.raises(IntegrityError):
                        async with session.begin_nested():
                            session.add(
                                RoomAllocation(
                                    tenant_id=tenant_seed.tenant_a,
                                    booking_room_id=booking_room_ids[2],
                                    property_id=tenant_seed.property_a,
                                    room_id=room_a_id,
                                    room_type_id=room_type_a_id,
                                    check_in=date(2026, 1, 2),
                                    check_out=date(2026, 1, 4),
                                    status="confirmed",
                                )
                            )
                            await session.flush()
        finally:
            await runtime_engine.dispose()

    asyncio.run(verify_constraints())


def test_missing_tenant_context_fails_closed(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def query_without_context() -> tuple[int, bool]:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                count = await session.scalar(select(func.count()).select_from(Property))
                try:
                    session.add(
                        Property(
                            tenant_id=tenant_seed.tenant_a,
                            company_id=tenant_seed.company_a,
                            slug=f"no-context-{uuid4().hex}",
                            name="Must be blocked",
                            timezone="UTC",
                        )
                    )
                    await session.flush()
                except DBAPIError as exc:
                    await session.rollback()
                    assert getattr(exc.orig, "sqlstate", None) == "42501"
                    return int(count or 0), True
                return int(count or 0), False
        finally:
            await engine.dispose()

    count, insert_blocked = asyncio.run(query_without_context())
    assert count == 0
    assert insert_blocked


def test_connection_pool_does_not_leak_transaction_local_tenant_context(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def verify_pool_reset() -> tuple[int, int, int, str | None, int]:
        engine = create_async_engine(
            database_urls.runtime,
            pool_size=1,
            max_overflow=0,
            pool_pre_ping=True,
        )
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ):
                    first_pid = await session.scalar(text("SELECT pg_backend_pid()"))

            rollback_pid: int | None = None
            with pytest.raises(RuntimeError, match="force transaction rollback"):
                async with factory() as session:
                    async with verified_tenant_transaction(
                        session,
                        user_id=tenant_seed.user_a,
                        tenant_id=tenant_seed.tenant_a,
                    ):
                        rollback_pid = await session.scalar(text("SELECT pg_backend_pid()"))
                        raise RuntimeError("force transaction rollback")

            async with engine.connect() as connection:
                async with connection.begin():
                    final_pid = await connection.scalar(text("SELECT pg_backend_pid()"))
                    tenant_setting = await connection.scalar(
                        text("SELECT NULLIF(current_setting('app.tenant_id', true), '')")
                    )
                    visible_count = await connection.scalar(
                        select(func.count()).select_from(Property)
                    )
            assert rollback_pid is not None
            return (
                int(first_pid),
                rollback_pid,
                int(final_pid),
                tenant_setting,
                int(visible_count or 0),
            )
        finally:
            await engine.dispose()

    first_pid, rollback_pid, final_pid, tenant_setting, visible_count = asyncio.run(
        verify_pool_reset()
    )
    assert first_pid == rollback_pid == final_pid
    assert tenant_setting is None
    assert visible_count == 0


def test_membership_is_required_to_establish_tenant_context(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def request_unmembered_tenant() -> None:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_b,
                ):
                    pytest.fail("A user without an active membership gained tenant access.")
        finally:
            await engine.dispose()

    with pytest.raises(TenantMembershipRequired):
        asyncio.run(request_unmembered_tenant())


def test_super_admin_access_is_audited_before_read(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def read_as_platform_admin() -> tuple[UUID, UUID | None]:
        engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                async with audited_platform_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_b,
                    reason="Support request INC-12345",
                    request_id="request-test-1",
                ) as context:
                    repository = PropertyRepository(TenantDatabase(session, context))
                    property_record = await repository.get(tenant_seed.property_b)
                    assert property_record is not None
                    return property_record.id, context.company_id
        finally:
            await engine.dispose()

    property_id, company_id = asyncio.run(read_as_platform_admin())
    assert property_id == tenant_seed.property_b
    assert company_id is not None

    async def verify_audit() -> AuditLog | None:
        engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                return await session.scalar(
                    select(AuditLog).where(
                        AuditLog.tenant_id == tenant_seed.tenant_b,
                        AuditLog.request_id == "request-test-1",
                        AuditLog.action == "super_admin.tenant_access",
                    )
                )
        finally:
            await engine.dispose()

    audit_record = asyncio.run(verify_audit())
    assert audit_record is not None
    assert audit_record.actor_user_id == tenant_seed.user_a
    assert audit_record.reason == "Support request INC-12345"


def test_runtime_role_is_not_owner_and_does_not_bypass_rls(
    database_urls: DatabaseUrls,
) -> None:
    async def inspect_runtime_role() -> tuple[
        str, bool, bool, bool, bool, bool, str, bool, bool, str, bool, bool, bool, bool, bool
    ]:
        engine = create_async_engine(database_urls.admin)
        try:
            async with engine.connect() as connection:
                values = await connection.execute(
                    text(
                        """
                        SELECT runtime.rolname,
                               runtime.rolbypassrls,
                               runtime.rolsuper,
                               runtime.rolcreatedb,
                               runtime.rolcreaterole,
                               runtime.rolcanlogin,
                               pg_get_userbyid(table_info.relowner),
                               table_info.relrowsecurity,
                               table_info.relforcerowsecurity,
                               migration.rolname,
                               migration.rolbypassrls,
                               has_schema_privilege('hotel_runtime', 'public', 'CREATE'),
                               pg_has_role('hotel_runtime', 'hotel_migrator', 'member'),
                               has_column_privilege(
                                   'hotel_runtime',
                                   'public.notification_outbox',
                                   'tenant_id',
                                   'SELECT'
                               ),
                               has_column_privilege(
                                   'hotel_runtime',
                                   'public.notification_outbox',
                                   'idempotency_key',
                                   'SELECT'
                               )
                        FROM pg_roles AS runtime
                        JOIN pg_roles AS migration
                          ON migration.rolname = 'hotel_migrator'
                        JOIN pg_class AS table_info
                          ON table_info.relname = 'properties'
                        JOIN pg_namespace AS namespace
                          ON namespace.oid = table_info.relnamespace
                         AND namespace.nspname = current_schema()
                        WHERE runtime.rolname = 'hotel_runtime'
                        """
                    )
                )
                return values.one()
        finally:
            await engine.dispose()

    (
        role_name,
        bypass_rls,
        is_superuser,
        can_create_database,
        can_create_roles,
        can_login,
        table_owner,
        rls_enabled,
        rls_forced,
        migration_role,
        migration_bypasses_rls,
        can_create_schema_objects,
        has_migration_role,
        can_select_outbox_tenant_id,
        can_select_outbox_idempotency_key,
    ) = asyncio.run(inspect_runtime_role())
    assert role_name == "hotel_runtime"
    assert not bypass_rls
    assert not is_superuser
    assert not can_create_database
    assert not can_create_roles
    assert can_login
    assert table_owner != role_name
    assert migration_role == "hotel_migrator"
    assert table_owner == migration_role
    assert rls_enabled
    assert rls_forced
    assert not migration_bypasses_rls
    assert not can_create_schema_objects
    assert not has_migration_role
    assert can_select_outbox_tenant_id
    assert can_select_outbox_idempotency_key

    async def connected_runtime_role() -> str:
        engine = create_async_engine(database_urls.runtime)
        try:
            async with engine.connect() as connection:
                return await connection.scalar(text("SELECT current_user"))
        finally:
            await engine.dispose()

    assert asyncio.run(connected_runtime_role()) == role_name


def test_background_worker_role_is_not_owner_or_rls_bypass(
    database_urls: DatabaseUrls,
) -> None:
    async def inspect_worker_role() -> tuple[
        str, bool, bool, bool, bool, str, bool, bool, bool, bool, bool
    ]:
        engine = create_async_engine(database_urls.admin)
        try:
            async with engine.connect() as connection:
                row = await connection.execute(
                    text(
                        """
                        SELECT worker.rolname,
                               worker.rolbypassrls,
                               worker.rolsuper,
                               worker.rolcreatedb,
                               worker.rolcreaterole,
                               pg_get_userbyid(table_info.relowner),
                               table_info.relforcerowsecurity,
                               has_table_privilege('hotel_worker', 'report_jobs', 'SELECT'),
                               has_table_privilege('hotel_worker', 'report_jobs', 'UPDATE'),
                               has_table_privilege(
                                   'hotel_worker', 'notification_outbox', 'INSERT'
                               ),
                               has_table_privilege('hotel_worker', 'notification_outbox', 'DELETE')
                        FROM pg_roles AS worker
                        JOIN pg_class AS table_info
                          ON table_info.relname = 'report_jobs'
                        JOIN pg_namespace AS namespace
                          ON namespace.oid = table_info.relnamespace
                         AND namespace.nspname = current_schema()
                        WHERE worker.rolname = 'hotel_worker'
                        """
                    )
                )
                return row.one()
        finally:
            await engine.dispose()

    (
        role_name,
        bypass_rls,
        is_superuser,
        can_create_database,
        can_create_roles,
        owner,
        forced,
        can_read_reports,
        can_update_reports,
        can_enqueue_notifications,
        can_delete_notifications,
    ) = asyncio.run(inspect_worker_role())
    assert role_name == "hotel_worker"
    assert not bypass_rls
    assert not is_superuser
    assert not can_create_database
    assert not can_create_roles
    assert owner != role_name
    assert forced
    assert can_read_reports
    assert can_update_reports
    assert can_enqueue_notifications
    assert not can_delete_notifications


def test_background_worker_enumerates_only_active_tenants_and_scopes_jobs(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    async def verify_worker_scope() -> tuple[list[UUID], UUID | None, UUID | None]:
        engine = create_async_engine(database_urls.admin)
        try:
            async with engine.connect() as connection:
                async with connection.begin():
                    await connection.execute(
                        update(Tenant)
                        .where(Tenant.id == tenant_seed.tenant_b)
                        .values(status="suspended")
                    )
                    await connection.execute(text("SET LOCAL ROLE hotel_worker"))
                    active_tenants = list(
                        await connection.scalars(
                            select(Tenant.id).where(
                                Tenant.id.in_((tenant_seed.tenant_a, tenant_seed.tenant_b))
                            )
                        )
                    )
                    await connection.execute(
                        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                        {"tenant_id": str(tenant_seed.tenant_a)},
                    )
                    hidden_job = await connection.scalar(
                        select(ReportJob.id).where(ReportJob.id == tenant_seed.report_job_b)
                    )
                    await connection.execute(
                        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                        {"tenant_id": str(tenant_seed.tenant_b)},
                    )
                    visible_job = await connection.scalar(
                        select(ReportJob.id).where(ReportJob.id == tenant_seed.report_job_b)
                    )
                    return active_tenants, hidden_job, visible_job
        finally:
            await engine.dispose()

    active_tenants, hidden_job, visible_job = asyncio.run(verify_worker_scope())
    assert active_tenants == [tenant_seed.tenant_a]
    assert hidden_job is None
    assert visible_job == tenant_seed.report_job_b


def test_every_tenant_owned_table_has_tenant_id_and_forced_rls(
    database_urls: DatabaseUrls,
) -> None:
    async def inspect_tenant_tables() -> dict[str, tuple[bool, bool, bool]]:
        engine = create_async_engine(database_urls.admin)
        try:
            async with engine.connect() as connection:
                result = await connection.execute(
                    text(
                        """
                        SELECT table_info.relname,
                               table_info.relrowsecurity,
                               table_info.relforcerowsecurity,
                               EXISTS (
                                   SELECT 1
                                   FROM information_schema.columns AS column_info
                                   WHERE column_info.table_schema = current_schema()
                                     AND column_info.table_name = table_info.relname
                                     AND column_info.column_name = 'tenant_id'
                                     AND column_info.is_nullable = 'NO'
                               )
                        FROM pg_class AS table_info
                        JOIN pg_namespace AS namespace
                          ON namespace.oid = table_info.relnamespace
                         AND namespace.nspname = current_schema()
                        WHERE table_info.relname IN (
                            'companies',
                            'user_memberships',
                            'properties',
                            'guests',
                            'bookings',
                            'audit_logs',
                            'website_assets',
                            'website_contact_submissions',
                            'report_jobs',
                            'notification_outbox'
                        )
                        """
                    )
                )
                return {row[0]: (row[1], row[2], row[3]) for row in result}
        finally:
            await engine.dispose()

    tables = asyncio.run(inspect_tenant_tables())
    assert set(tables) == {
        "companies",
        "user_memberships",
        "properties",
        "guests",
        "bookings",
        "audit_logs",
        "website_assets",
        "website_contact_submissions",
        "report_jobs",
        "notification_outbox",
    }
    assert all(
        tenant_column and enabled and forced for enabled, forced, tenant_column in tables.values()
    )


def test_room_type_reference_cannot_cross_tenant_or_property(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    foreign_room_type_id = uuid4()

    async def verify_room_type_isolation() -> None:
        admin_engine = create_async_engine(database_urls.admin)
        try:
            admin_factory = async_sessionmaker(admin_engine, expire_on_commit=False)
            async with admin_factory.begin() as session:
                session.add(
                    RoomType(
                        id=foreign_room_type_id,
                        tenant_id=tenant_seed.tenant_b,
                        property_id=tenant_seed.property_b,
                        code=f"TYPE-{foreign_room_type_id.hex}",
                        name="Tenant B room type",
                        base_occupancy=1,
                        max_occupancy=2,
                    )
                )
                await session.flush()
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        session.add(
                            Room(
                                tenant_id=tenant_seed.tenant_a,
                                property_id=tenant_seed.property_a,
                                room_type_id=foreign_room_type_id,
                                room_number=f"ROOM-{uuid4().hex}",
                            )
                        )
                        await session.flush()
        finally:
            await admin_engine.dispose()

        runtime_engine = create_async_engine(database_urls.runtime)
        try:
            runtime_factory = async_sessionmaker(runtime_engine, expire_on_commit=False)
            async with runtime_factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ) as context:
                    repository = CompanyAdminRepository(TenantDatabase(session, context))
                    room = await repository.create_room(
                        tenant_seed.property_b,
                        {
                            "room_type_id": foreign_room_type_id,
                            "room_number": "cross-tenant",
                            "floor_label": None,
                            "operational_status": "active",
                        },
                    )
                    assert room is None
        finally:
            await runtime_engine.dispose()

    asyncio.run(verify_room_type_isolation())


def test_tenant_a_cannot_read_tenant_b_website_asset(
    database_urls: DatabaseUrls,
    tenant_seed: TenantSeed,
) -> None:
    asset_a_id = uuid4()
    asset_b_id = uuid4()

    async def verify_asset_isolation() -> bool:
        admin_engine = create_async_engine(database_urls.admin)
        try:
            factory = async_sessionmaker(admin_engine)
            async with factory.begin() as session:
                template_id = await session.scalar(
                    select(WebsiteTemplate.id).where(WebsiteTemplate.code == "classic-hotel")
                )
                assert template_id is not None
                website_a = TenantWebsite(
                    tenant_id=tenant_seed.tenant_a,
                    template_id=template_id,
                )
                website_b = TenantWebsite(
                    tenant_id=tenant_seed.tenant_b,
                    template_id=template_id,
                )
                session.add_all([website_a, website_b])
                await session.flush()
                session.add_all(
                    [
                        WebsiteAsset(
                            id=asset_a_id,
                            tenant_id=tenant_seed.tenant_a,
                            website_id=website_a.id,
                            blob_key=f"{tenant_seed.tenant_a}/{asset_a_id}.png",
                            kind="logo",
                            media_type="image/png",
                            original_filename="tenant-a.png",
                            byte_length=8,
                        ),
                        WebsiteAsset(
                            id=asset_b_id,
                            tenant_id=tenant_seed.tenant_b,
                            website_id=website_b.id,
                            blob_key=f"{tenant_seed.tenant_b}/{asset_b_id}.png",
                            kind="logo",
                            media_type="image/png",
                            original_filename="tenant-b.png",
                            byte_length=8,
                        ),
                    ]
                )
        finally:
            await admin_engine.dispose()

        runtime_engine = create_async_engine(database_urls.runtime)
        try:
            factory = async_sessionmaker(runtime_engine)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=tenant_seed.user_a,
                    tenant_id=tenant_seed.tenant_a,
                ):
                    own_asset = await session.scalar(
                        select(WebsiteAsset).where(WebsiteAsset.id == asset_a_id)
                    )
                    other_asset = await session.scalar(
                        select(WebsiteAsset).where(WebsiteAsset.id == asset_b_id)
                    )
                    return own_asset is not None and other_asset is None
        finally:
            await runtime_engine.dispose()

    assert asyncio.run(verify_asset_isolation())
