import asyncio
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from hotel_management.db.booking_repositories import BookingRepository
from hotel_management.db.models import (
    AuditLog,
    Booking,
    BookingRoom,
    BookingStatusHistory,
    Company,
    Guest,
    GuestCharge,
    GuestLedgerEntry,
    HousekeepingTask,
    Permission,
    Property,
    Role,
    RolePermission,
    Room,
    RoomAllocation,
    RoomType,
    Tenant,
    User,
    UserMembership,
    UserRole,
)
from hotel_management.db.tenant import TenantDatabase, verified_tenant_transaction
from hotel_management.services.booking_engine import BookingEngine
from hotel_management.services.front_desk import (
    FrontDeskAssigneeNotAllowed,
    FrontDeskConflict,
    FrontDeskIdempotencyConflict,
    FrontDeskRoomNotReady,
    FrontDeskService,
)

pytestmark = pytest.mark.postgres


@pytest.fixture
def front_desk_seed() -> tuple[str, str, dict[str, object]]:
    admin_url = os.getenv("TEST_DATABASE_ADMIN_URL")
    runtime_url = os.getenv("TEST_DATABASE_RUNTIME_URL")
    if not admin_url or not runtime_url:
        pytest.fail(
            "Front-desk tests require TEST_DATABASE_ADMIN_URL and "
            "TEST_DATABASE_RUNTIME_URL. SQLite is not used.",
            pytrace=False,
        )

    tenant_id, company_id, user_id, other_user_id = uuid4(), uuid4(), uuid4(), uuid4()
    property_id, room_type_id, room_id = uuid4(), uuid4(), uuid4()
    guest_id, booking_id, booking_room_id, allocation_id = (
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
    )
    check_in = datetime.now(UTC).date()
    check_out = check_in + timedelta(days=2)

    async def insert_seed() -> None:
        engine = create_async_engine(admin_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory.begin() as session:
                session.add_all(
                    [
                        User(
                            id=user_id,
                            normalized_email=f"{user_id}@frontdesk.test",
                            display_name="Front Desk User",
                        ),
                        User(
                            id=other_user_id,
                            normalized_email=f"{other_user_id}@frontdesk.test",
                            display_name="Other Staff User",
                        ),
                        Tenant(id=tenant_id, slug=f"frontdesk-{tenant_id.hex}"),
                    ]
                )
                await session.flush()
                session.add(
                    Company(
                        id=company_id,
                        tenant_id=tenant_id,
                        legal_name="Front Desk Test Company",
                        display_name="Front Desk Test",
                    )
                )
                session.add(
                    UserMembership(
                        tenant_id=tenant_id,
                        company_id=company_id,
                        user_id=user_id,
                        status="active",
                    )
                )
                session.add(
                    UserMembership(
                        tenant_id=tenant_id,
                        company_id=company_id,
                        user_id=other_user_id,
                        status="active",
                    )
                )
                await session.flush()
                session.add_all(
                    [
                        Property(
                            id=property_id,
                            tenant_id=tenant_id,
                            company_id=company_id,
                            slug=f"property-{property_id.hex}",
                            name="Front Desk Test Property",
                            timezone="UTC",
                            currency="USD",
                            tax_rate=Decimal("10.00"),
                        ),
                        RoomType(
                            id=room_type_id,
                            tenant_id=tenant_id,
                            property_id=property_id,
                            code="standard",
                            name="Standard",
                            base_occupancy=1,
                            max_occupancy=2,
                        ),
                        Room(
                            id=room_id,
                            tenant_id=tenant_id,
                            property_id=property_id,
                            room_type_id=room_type_id,
                            room_number="301",
                            operational_status="active",
                            housekeeping_status="ready",
                        ),
                        Guest(
                            id=guest_id,
                            tenant_id=tenant_id,
                            first_name="Front",
                            last_name="Desk",
                            normalized_email=f"{guest_id}@guest.test",
                            preferred_locale="en-US",
                        ),
                        Booking(
                            id=booking_id,
                            tenant_id=tenant_id,
                            property_id=property_id,
                            guest_id=guest_id,
                            booking_code=f"FD-{booking_id.hex[:12].upper()}",
                            status="checked_in",
                            check_in=check_in,
                            check_out=check_out,
                            total_amount=Decimal("220.00"),
                            currency="USD",
                            adult_count=2,
                            child_count=1,
                            source="admin",
                            special_requests="Quiet room, please.",
                        ),
                    ]
                )
                await session.flush()
                session.add(
                    BookingRoom(
                        id=booking_room_id,
                        tenant_id=tenant_id,
                        booking_id=booking_id,
                        property_id=property_id,
                        room_type_id=room_type_id,
                        line_number=1,
                        adults=1,
                        children=0,
                        currency="USD",
                        room_amount=Decimal("200.00"),
                        tax_amount=Decimal("20.00"),
                        discount_amount=Decimal("0.00"),
                        rate_snapshot={},
                    )
                )
                await session.flush()
                session.add_all(
                    [
                        GuestLedgerEntry(
                            tenant_id=tenant_id,
                            property_id=property_id,
                            guest_id=guest_id,
                            booking_id=booking_id,
                            booking_room_id=booking_room_id,
                            entry_type="room_charge",
                            side="debit",
                            amount=Decimal("200.00"),
                            currency="USD",
                            description="Room charge",
                        ),
                        GuestLedgerEntry(
                            tenant_id=tenant_id,
                            property_id=property_id,
                            guest_id=guest_id,
                            booking_id=booking_id,
                            booking_room_id=booking_room_id,
                            entry_type="tax",
                            side="debit",
                            amount=Decimal("20.00"),
                            currency="USD",
                            tax_rate_snapshot=Decimal("10.00"),
                            description="Room tax",
                        ),
                    ]
                )
                await session.flush()
                session.add_all(
                    [
                        RoomAllocation(
                            id=allocation_id,
                            tenant_id=tenant_id,
                            booking_room_id=booking_room_id,
                            property_id=property_id,
                            room_id=room_id,
                            room_type_id=room_type_id,
                            check_in=check_in,
                            check_out=check_out,
                            status="checked_in",
                        ),
                        BookingStatusHistory(
                            tenant_id=tenant_id,
                            booking_id=booking_id,
                            sequence_no=1,
                            from_status="confirmed",
                            to_status="checked_in",
                            actor_user_id=user_id,
                        ),
                    ]
                )
        finally:
            await engine.dispose()

    asyncio.run(insert_seed())
    return (
        runtime_url,
        user_id.hex,
        {
            "tenant_id": tenant_id,
            "company_id": company_id,
            "user_id": user_id,
            "other_user_id": other_user_id,
            "property_id": property_id,
            "room_type_id": room_type_id,
            "room_id": room_id,
            "guest_id": guest_id,
            "booking_id": booking_id,
            "booking_room_id": booking_room_id,
            "allocation_id": allocation_id,
            "check_in": check_in,
            "check_out": check_out,
        },
    )


def test_housekeeping_assignment_reads_only_tenant_operational_staff(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    staff_user_id = seed["other_user_id"]
    property_id = seed["property_id"]
    room_id = seed["room_id"]
    foreign_tenant_id = uuid4()
    foreign_company_id = uuid4()
    foreign_user_id = uuid4()
    foreign_role_id = uuid4()
    local_role_id = uuid4()
    manager_role_id = uuid4()
    task_id = uuid4()

    async def seed_staff() -> None:
        engine = create_async_engine(os.getenv("TEST_DATABASE_ADMIN_URL", ""))
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory.begin() as session:
                permission = await session.scalar(
                    select(Permission).where(Permission.code == "housekeeping.task.update")
                )
                assert permission is not None
                manager_permission = await session.scalar(
                    select(Permission).where(Permission.code == "housekeeping.manage")
                )
                assert manager_permission is not None
                session.add_all(
                    [
                        Tenant(id=foreign_tenant_id, slug=f"foreign-{foreign_tenant_id.hex}"),
                        User(
                            id=foreign_user_id,
                            normalized_email=f"{foreign_user_id}@frontdesk.test",
                            display_name="Foreign Housekeeper",
                        ),
                        Role(
                            id=local_role_id,
                            tenant_id=tenant_id,
                            code="test_housekeeping_staff",
                            name="Test Housekeeping Staff",
                            scope="tenant",
                        ),
                        Role(
                            id=foreign_role_id,
                            tenant_id=foreign_tenant_id,
                            code="test_housekeeping_staff",
                            name="Test Housekeeping Staff",
                            scope="tenant",
                        ),
                        Role(
                            id=manager_role_id,
                            tenant_id=tenant_id,
                            code="test_housekeeping_manager",
                            name="Test Housekeeping Manager",
                            scope="tenant",
                        ),
                    ]
                )
                await session.flush()
                session.add(
                    Company(
                        id=foreign_company_id,
                        tenant_id=foreign_tenant_id,
                        legal_name="Foreign Test Company",
                        display_name="Foreign Test Company",
                    )
                )
                await session.flush()
                session.add_all(
                    [
                        UserMembership(
                            tenant_id=foreign_tenant_id,
                            company_id=foreign_company_id,
                            user_id=foreign_user_id,
                            status="active",
                        ),
                        RolePermission(
                            tenant_id=tenant_id,
                            role_id=local_role_id,
                            permission_id=permission.id,
                        ),
                        RolePermission(
                            tenant_id=foreign_tenant_id,
                            role_id=foreign_role_id,
                            permission_id=permission.id,
                        ),
                        RolePermission(
                            tenant_id=tenant_id,
                            role_id=manager_role_id,
                            permission_id=manager_permission.id,
                        ),
                        UserRole(
                            tenant_id=tenant_id,
                            user_id=user_id,
                            role_id=manager_role_id,
                        ),
                        UserRole(
                            tenant_id=tenant_id,
                            user_id=staff_user_id,
                            role_id=local_role_id,
                        ),
                        UserRole(
                            tenant_id=foreign_tenant_id,
                            user_id=foreign_user_id,
                            role_id=foreign_role_id,
                        ),
                        HousekeepingTask(
                            id=task_id,
                            tenant_id=tenant_id,
                            property_id=property_id,
                            room_id=room_id,
                            status="open",
                            priority="normal",
                            created_by_user_id=user_id,
                            updated_by_user_id=user_id,
                        ),
                    ]
                )
        finally:
            await engine.dispose()

    asyncio.run(seed_staff())

    async def assign_staff() -> None:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=user_id, tenant_id=tenant_id
                ) as context:
                    service = FrontDeskService(TenantDatabase(session, context))
                    assignees = await service.list_assignees("housekeeping.task.update")
                    assert assignees == [
                        {"user_id": staff_user_id, "display_name": "Other Staff User"}
                    ]
                    assigned = await service.assign_housekeeping(task_id, staff_user_id)
                    assert assigned["assigned_to_user_id"] == staff_user_id
                    assert assigned["assigned_to_name"] == "Other Staff User"
                    with pytest.raises(FrontDeskAssigneeNotAllowed):
                        await service.assign_housekeeping(task_id, foreign_user_id)

            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=staff_user_id, tenant_id=tenant_id
                ):
                    visible_membership = await session.scalar(
                        select(UserMembership.id).where(UserMembership.user_id == user_id)
                    )
                    assert visible_membership is None
        finally:
            await engine.dispose()

    asyncio.run(assign_staff())


def test_checkout_atomically_creates_housekeeping_and_blocks_dirty_room(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    property_id = seed["property_id"]
    room_id = seed["room_id"]
    booking_id = seed["booking_id"]
    room_type_id = seed["room_type_id"]

    async def run() -> None:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=user_id,
                    tenant_id=tenant_id,
                ) as context:
                    await BookingEngine(TenantDatabase(session, context)).register_offline_payment(
                        booking_id,
                        Decimal("220.00"),
                        "Checkout test settlement",
                        f"checkout-{booking_id}",
                    )
                    result = await FrontDeskService(TenantDatabase(session, context)).check_out(
                        booking_id, "Guest departed."
                    )
                    assert result["status"] == "CHECKED_OUT"
                    assert len(result["housekeeping_task_ids"]) == 1
                    room = await session.scalar(
                        select(Room).where(
                            Room.tenant_id == tenant_id,
                            Room.id == room_id,
                        )
                    )
                    allocation = await session.scalar(
                        select(RoomAllocation).where(
                            RoomAllocation.tenant_id == tenant_id,
                            RoomAllocation.booking_room_id == seed["booking_room_id"],
                        )
                    )
                    task = await session.scalar(
                        select(HousekeepingTask).where(
                            HousekeepingTask.tenant_id == tenant_id,
                            HousekeepingTask.id == result["housekeeping_task_ids"][0],
                        )
                    )
                    audit = await session.scalar(
                        select(AuditLog).where(
                            AuditLog.tenant_id == tenant_id,
                            AuditLog.action == "frontdesk.guest_checked_out",
                            AuditLog.entity_id == booking_id,
                        )
                    )
                    available_count = await BookingRepository(
                        TenantDatabase(session, context)
                    ).available_room_count(
                        property_id,
                        room_type_id,
                        seed["check_in"],
                        seed["check_out"],
                    )
                    assert room is not None and room.housekeeping_status == "dirty"
                    assert allocation is not None and allocation.status == "released"
                    assert task is not None and task.status == "open"
                    assert audit is not None
                    assert available_count == 0
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_checkout_includes_unpaid_guest_charges(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    booking_id = seed["booking_id"]

    async def run() -> None:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=user_id,
                    tenant_id=tenant_id,
                ) as context:
                    database = TenantDatabase(session, context)
                    await BookingEngine(database).register_offline_payment(
                        booking_id,
                        Decimal("220.00"),
                        "Checkout test settlement",
                        f"checkout-payment-{booking_id}",
                    )
                    await FrontDeskService(database).add_charge(
                        booking_id=booking_id,
                        charge_code="MINIBAR",
                        description="Minibar",
                        quantity=Decimal("1"),
                        unit_amount=Decimal("10.00"),
                        idempotency_key=f"checkout-charge-{booking_id}",
                    )
                    with pytest.raises(
                        FrontDeskConflict,
                        match="outstanding balance of 11.00 USD",
                    ):
                        await FrontDeskService(database).check_out(
                            booking_id, "Guest departed."
                        )
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_checkout_rejects_an_outstanding_balance(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    booking_id = seed["booking_id"]

    async def run() -> None:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=user_id,
                    tenant_id=tenant_id,
                ) as context:
                    with pytest.raises(
                        FrontDeskConflict,
                        match="outstanding balance of 220.00 USD",
                    ):
                        await FrontDeskService(TenantDatabase(session, context)).check_out(
                            booking_id, "Guest departed."
                        )
                    booking = await session.scalar(
                        select(Booking).where(
                            Booking.tenant_id == tenant_id,
                            Booking.id == booking_id,
                        )
                    )
                    assert booking is not None and booking.status == "checked_in"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_checkin_rejects_room_with_pending_housekeeping(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    room_id = seed["room_id"]
    booking_id = seed["booking_id"]
    allocation_id = seed["allocation_id"]

    async def run() -> None:
        admin_engine = create_async_engine(os.environ["TEST_DATABASE_ADMIN_URL"])
        try:
            admin_factory = async_sessionmaker(admin_engine, expire_on_commit=False)
            async with admin_factory.begin() as session:
                room = await session.get(Room, room_id)
                booking = await session.get(Booking, booking_id)
                allocation = await session.get(RoomAllocation, allocation_id)
                assert room is not None and booking is not None and allocation is not None
                room.housekeeping_status = "dirty"
                booking.status = "confirmed"
                allocation.status = "confirmed"
        finally:
            await admin_engine.dispose()

        runtime_engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(runtime_engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=user_id,
                    tenant_id=tenant_id,
                ) as context:
                    with pytest.raises(FrontDeskRoomNotReady):
                        await FrontDeskService(TenantDatabase(session, context)).check_in(
                            booking_id, None
                        )
                    booking = await session.scalar(
                        select(Booking).where(
                            Booking.tenant_id == tenant_id,
                            Booking.id == booking_id,
                        )
                    )
                    assert booking is not None and booking.status == "confirmed"
        finally:
            await runtime_engine.dispose()

    asyncio.run(run())


def test_completing_housekeeping_marks_room_ready(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    room_id = seed["room_id"]
    property_id = seed["property_id"]

    async def run() -> None:
        engine = create_async_engine(runtime_url)
        task_id = uuid4()
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=user_id, tenant_id=tenant_id
                ) as context:
                    room = await session.scalar(
                        select(Room).where(
                            Room.tenant_id == tenant_id,
                            Room.id == room_id,
                        )
                    )
                    assert room is not None
                    room.housekeeping_status = "cleaning"
                    session.add(
                        HousekeepingTask(
                            id=task_id,
                            tenant_id=tenant_id,
                            property_id=property_id,
                            room_id=room_id,
                            status="in_progress",
                            priority="normal",
                            created_by_user_id=user_id,
                            updated_by_user_id=user_id,
                        )
                    )
                    await session.flush()
                    result = await FrontDeskService(
                        TenantDatabase(session, context)
                    ).transition_housekeeping(task_id, "completed", "Room inspected.")
                    assert result["status"] == "completed"
                    assert room.housekeeping_status == "ready"
                    audit = await session.scalar(
                        select(AuditLog).where(
                            AuditLog.tenant_id == tenant_id,
                            AuditLog.entity_id == task_id,
                            AuditLog.action == "housekeeping.task_status_changed",
                        )
                    )
                    assert audit is not None
                    assert audit.details["reason"] == "Room inspected."
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_guest_charges_are_server_taxed_and_idempotent(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    booking_id = seed["booking_id"]

    async def run() -> None:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=user_id, tenant_id=tenant_id
                ) as context:
                    service = FrontDeskService(TenantDatabase(session, context))
                    values = {
                        "booking_id": booking_id,
                        "charge_code": "MINIBAR",
                        "description": "Minibar items",
                        "quantity": Decimal("2"),
                        "unit_amount": Decimal("10.00"),
                        "idempotency_key": "frontdesk-charge-idem-key",
                    }
                    first = await service.add_charge(**values)
                    replay = await service.add_charge(**values)
                    assert first.id == replay.id
                    assert first.tax_amount == Decimal("2.00")
                    charges = list(
                        await session.scalars(
                            select(GuestCharge).where(
                                GuestCharge.tenant_id == tenant_id,
                                GuestCharge.booking_id == booking_id,
                            )
                        )
                    )
                    assert len(charges) == 1
                    changed = {**values, "unit_amount": Decimal("12.00")}
                    with pytest.raises(FrontDeskIdempotencyConflict):
                        await service.add_charge(**changed)
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_maintenance_cannot_take_in_house_room_out_of_service(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    property_id = seed["property_id"]
    room_id = seed["room_id"]

    async def run() -> None:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=user_id, tenant_id=tenant_id
                ) as context:
                    with pytest.raises(FrontDeskConflict):
                        await FrontDeskService(
                            TenantDatabase(session, context)
                        ).create_maintenance_work_order(
                            property_id=property_id,
                            room_id=room_id,
                            title="Leaking sink",
                            description="Repair bathroom sink.",
                            priority="high",
                        )
                    room = await session.scalar(
                        select(Room).where(
                            Room.tenant_id == tenant_id,
                            Room.id == room_id,
                        )
                    )
                    assert room is not None and room.operational_status == "active"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_housekeeping_task_cannot_be_created_while_guest_is_in_house(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    property_id = seed["property_id"]
    room_id = seed["room_id"]

    async def run() -> None:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=user_id, tenant_id=tenant_id
                ) as context:
                    with pytest.raises(FrontDeskConflict):
                        await FrontDeskService(
                            TenantDatabase(session, context)
                        ).create_housekeeping_task(
                            property_id=property_id,
                            room_id=room_id,
                            priority="normal",
                            instructions="Attempted cleaning.",
                        )
                    room = await session.scalar(
                        select(Room).where(
                            Room.tenant_id == tenant_id,
                            Room.id == room_id,
                        )
                    )
                    assert room is not None
                    assert room.housekeeping_status == "ready"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_arrivals_include_guest_and_booking_details(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    property_id = seed["property_id"]

    async def run() -> None:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=user_id, tenant_id=tenant_id
                ) as context:
                    _, arrivals = await FrontDeskService(TenantDatabase(session, context)).arrivals(
                        property_id, seed["check_in"]
                    )
                    assert len(arrivals) == 1
                    guest = arrivals[0]
                    assert guest["guest_preferred_locale"] == "en-US"
                    assert guest["adult_count"] == 2
                    assert guest["child_count"] == 1
                    assert guest["special_requests"] == "Quiet room, please."
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_housekeeping_rejects_invalid_status_transition(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    property_id = seed["property_id"]
    room_id = seed["room_id"]
    task_id = uuid4()

    async def run() -> None:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=user_id, tenant_id=tenant_id
                ) as context:
                    session.add(
                        HousekeepingTask(
                            id=task_id,
                            tenant_id=tenant_id,
                            property_id=property_id,
                            room_id=room_id,
                            status="open",
                            priority="normal",
                            created_by_user_id=user_id,
                            updated_by_user_id=user_id,
                        )
                    )
                    await session.flush()
                    with pytest.raises(FrontDeskConflict):
                        await FrontDeskService(
                            TenantDatabase(session, context)
                        ).transition_housekeeping(task_id, "completed", None)
                    task = await session.scalar(
                        select(HousekeepingTask).where(
                            HousekeepingTask.tenant_id == tenant_id,
                            HousekeepingTask.id == task_id,
                        )
                    )
                    assert task is not None and task.status == "open"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_assigned_task_list_is_limited_to_assignee_and_current_tenant(
    front_desk_seed: tuple[str, str, dict[str, object]],
) -> None:
    runtime_url, _, seed = front_desk_seed
    tenant_id = seed["tenant_id"]
    user_id = seed["user_id"]
    other_user_id = seed["other_user_id"]
    property_id = seed["property_id"]
    room_id = seed["room_id"]
    assigned_task_id, other_staff_task_id, cross_tenant_task_id = uuid4(), uuid4(), uuid4()
    cross_tenant_id, cross_company_id, cross_user_id = uuid4(), uuid4(), uuid4()
    cross_property_id, cross_room_type_id, cross_room_id = uuid4(), uuid4(), uuid4()

    async def run() -> None:
        admin_engine = create_async_engine(os.environ["TEST_DATABASE_ADMIN_URL"])
        try:
            admin_factory = async_sessionmaker(admin_engine, expire_on_commit=False)
            async with admin_factory.begin() as session:
                session.add_all(
                    [
                        Tenant(id=cross_tenant_id, slug=f"cross-{cross_tenant_id.hex}"),
                        User(
                            id=cross_user_id,
                            normalized_email=f"{cross_user_id}@other-tenant.test",
                            display_name="Other Tenant Staff",
                        ),
                    ]
                )
                await session.flush()
                session.add_all(
                    [
                        Company(
                            id=cross_company_id,
                            tenant_id=cross_tenant_id,
                            legal_name="Other Tenant Company",
                            display_name="Other Tenant",
                        ),
                        UserMembership(
                            tenant_id=cross_tenant_id,
                            company_id=cross_company_id,
                            user_id=cross_user_id,
                            status="active",
                        ),
                        Property(
                            id=cross_property_id,
                            tenant_id=cross_tenant_id,
                            company_id=cross_company_id,
                            slug=f"other-{cross_property_id.hex}",
                            name="Other Tenant Property",
                            timezone="UTC",
                            currency="USD",
                        ),
                    ]
                )
                await session.flush()
                session.add(
                    RoomType(
                        id=cross_room_type_id,
                        tenant_id=cross_tenant_id,
                        property_id=cross_property_id,
                        code="standard",
                        name="Standard",
                        base_occupancy=1,
                        max_occupancy=2,
                    )
                )
                await session.flush()
                session.add(
                    Room(
                        id=cross_room_id,
                        tenant_id=cross_tenant_id,
                        property_id=cross_property_id,
                        room_type_id=cross_room_type_id,
                        room_number="801",
                        operational_status="active",
                        housekeeping_status="ready",
                    )
                )
                await session.flush()
                session.add_all(
                    [
                        HousekeepingTask(
                            id=assigned_task_id,
                            tenant_id=tenant_id,
                            property_id=property_id,
                            room_id=room_id,
                            assigned_to_user_id=user_id,
                            status="assigned",
                            priority="normal",
                            created_by_user_id=user_id,
                            updated_by_user_id=user_id,
                        ),
                        HousekeepingTask(
                            id=other_staff_task_id,
                            tenant_id=tenant_id,
                            property_id=property_id,
                            room_id=room_id,
                            assigned_to_user_id=other_user_id,
                            status="assigned",
                            priority="normal",
                            created_by_user_id=user_id,
                            updated_by_user_id=user_id,
                        ),
                        HousekeepingTask(
                            id=cross_tenant_task_id,
                            tenant_id=cross_tenant_id,
                            property_id=cross_property_id,
                            room_id=cross_room_id,
                            assigned_to_user_id=cross_user_id,
                            status="assigned",
                            priority="normal",
                            created_by_user_id=cross_user_id,
                            updated_by_user_id=cross_user_id,
                        ),
                    ]
                )
        finally:
            await admin_engine.dispose()

        runtime_engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(runtime_engine, expire_on_commit=False)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=user_id,
                    tenant_id=tenant_id,
                ) as context:
                    service = FrontDeskService(TenantDatabase(session, context))
                    tasks = await service.list_assigned_tasks()
                    cross_tenant_task = await session.scalar(
                        select(HousekeepingTask).where(
                            HousekeepingTask.id == cross_tenant_task_id
                        )
                    )
                    assert [task["id"] for task in tasks] == [assigned_task_id]
                    assert cross_tenant_task is None
        finally:
            await runtime_engine.dispose()

    asyncio.run(run())
