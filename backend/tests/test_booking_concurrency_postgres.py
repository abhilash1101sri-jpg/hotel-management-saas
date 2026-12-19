import asyncio
import os
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from hotel_management.api.booking_schemas import BookingRequest, GuestInput
from hotel_management.db.models import (
    Booking,
    Company,
    Property,
    Room,
    RoomRateCalendar,
    RoomRatePlan,
    RoomType,
    Tenant,
    User,
    UserMembership,
)
from hotel_management.db.tenant import TenantDatabase, verified_tenant_transaction
from hotel_management.services.booking_engine import BookingEngine, BookingUnavailable

pytestmark = pytest.mark.postgres


@pytest.fixture
def booking_seed() -> tuple[str, str, object, object, object]:
    admin_url = os.getenv("TEST_DATABASE_ADMIN_URL")
    runtime_url = os.getenv("TEST_DATABASE_RUNTIME_URL")
    if not admin_url or not runtime_url:
        pytest.fail(
            "Booking concurrency tests require TEST_DATABASE_ADMIN_URL and "
            "TEST_DATABASE_RUNTIME_URL. SQLite is not used.",
            pytrace=False,
        )
    tenant_id, user_id, company_id = uuid4(), uuid4(), uuid4()
    property_id, room_type_id, room_id, rate_plan_id = uuid4(), uuid4(), uuid4(), uuid4()
    check_in = date(2031, 2, 1)
    check_out = date(2031, 2, 3)

    async def insert_seed() -> None:
        engine = create_async_engine(admin_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory.begin() as session:
                session.add_all(
                    [
                        User(
                            id=user_id,
                            normalized_email=f"{user_id}@example.test",
                            display_name="Booking concurrency user",
                        ),
                        Tenant(id=tenant_id, slug=f"booking-{tenant_id.hex}"),
                    ]
                )
                await session.flush()
                session.add(
                    Company(
                        id=company_id,
                        tenant_id=tenant_id,
                        legal_name="Booking test company",
                        display_name="Booking test",
                    )
                )
                await session.flush()
                session.add(
                    UserMembership(
                        tenant_id=tenant_id,
                        company_id=company_id,
                        user_id=user_id,
                        status="active",
                    )
                )
                property_record = Property(
                    id=property_id,
                    tenant_id=tenant_id,
                    company_id=company_id,
                    slug=f"property-{property_id.hex}",
                    name="Concurrency test property",
                    timezone="UTC",
                    currency="USD",
                    tax_rate=Decimal("10.00"),
                )
                room_type = RoomType(
                    id=room_type_id,
                    tenant_id=tenant_id,
                    property_id=property_id,
                    code="standard",
                    name="Standard",
                    base_occupancy=1,
                    max_occupancy=2,
                )
                rate_plan = RoomRatePlan(
                    id=rate_plan_id,
                    tenant_id=tenant_id,
                    room_type_id=room_type_id,
                    code="flex",
                    name="Flexible",
                    currency="USD",
                    refundable=True,
                )
                session.add_all(
                    [
                        property_record,
                        room_type,
                        Room(
                            id=room_id,
                            tenant_id=tenant_id,
                            property_id=property_id,
                            room_type_id=room_type_id,
                            room_number="101",
                            operational_status="active",
                        ),
                        rate_plan,
                    ]
                )
                await session.flush()
                session.add_all(
                    [
                        RoomRateCalendar(
                            tenant_id=tenant_id,
                            room_rate_plan_id=rate_plan_id,
                            stay_date=stay_date,
                            amount=Decimal("100.00"),
                            currency="USD",
                        )
                        for stay_date in (check_in, date(2031, 2, 2), date(2031, 2, 3))
                    ]
                )
        finally:
            await engine.dispose()

    asyncio.run(insert_seed())
    return runtime_url, admin_url, tenant_id, user_id, {
        "property_id": property_id,
        "room_type_id": room_type_id,
        "rate_plan_id": rate_plan_id,
        "check_in": check_in,
        "check_out": check_out,
    }


def test_simultaneous_booking_requests_cannot_allocate_the_same_room(
    booking_seed: tuple[str, str, object, object, object],
) -> None:
    runtime_url, _, tenant_id, user_id, stay = booking_seed
    property_id = stay["property_id"]
    request = BookingRequest(
        property_id=property_id,
        room_type_id=stay["room_type_id"],
        rate_plan_id=stay["rate_plan_id"],
        check_in=stay["check_in"],
        check_out=stay["check_out"],
        adults=1,
        children=0,
        guest=GuestInput(first_name="Concurrent", last_name="Guest"),
    )
    barrier = asyncio.Barrier(2)

    async def attempt() -> str:
        engine = create_async_engine(runtime_url, pool_size=2, max_overflow=0)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            try:
                async with factory() as session:
                    async with verified_tenant_transaction(
                        session,
                        user_id=user_id,
                        tenant_id=tenant_id,
                    ) as context:
                        await barrier.wait()
                        await BookingEngine(TenantDatabase(session, context)).create_booking(
                            request,
                            source="admin",
                            public=False,
                            idempotency_key=str(uuid4()),
                        )
                return "created"
            except BookingUnavailable:
                return "unavailable"
            except IntegrityError:
                return "database_conflict"
        finally:
            await engine.dispose()

    async def run_attempts() -> list[str]:
        return await asyncio.gather(attempt(), attempt())

    outcomes = asyncio.run(run_attempts())
    assert outcomes.count("created") == 1
    assert sum(outcome in {"unavailable", "database_conflict"} for outcome in outcomes) == 1

    async def booking_totals() -> list[Decimal]:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine)
            async with factory() as session:
                async with verified_tenant_transaction(
                    session,
                    user_id=user_id,
                    tenant_id=tenant_id,
                ):
                    result = await session.scalars(
                        select(Booking.total_amount).where(
                                Booking.tenant_id == tenant_id,
                                Booking.property_id == property_id,
                        )
                    )
                    return list(result)
        finally:
            await engine.dispose()

    totals = asyncio.run(booking_totals())
    assert totals == [Decimal("220.00")]


def test_idempotent_replay_and_adjacent_half_open_stays(
    booking_seed: tuple[str, str, object, object, object],
) -> None:
    runtime_url, _, tenant_id, user_id, stay = booking_seed
    property_id = stay["property_id"]

    async def run() -> tuple[object, object]:
        engine = create_async_engine(runtime_url)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            first_request = BookingRequest(
                property_id=property_id,
                room_type_id=stay["room_type_id"],
                rate_plan_id=stay["rate_plan_id"],
                check_in=stay["check_in"],
                check_out=stay["check_out"],
                adults=1,
                children=0,
                guest=GuestInput(first_name="Adjacent", last_name="Guest"),
                payment_method="offline",
            )
            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=user_id, tenant_id=tenant_id
                ) as context:
                    first, _ = await BookingEngine(
                        TenantDatabase(session, context)
                    ).create_booking(
                        first_request,
                        source="admin",
                        public=False,
                        idempotency_key="same-booking-idempotency-key",
                    )
                    replay, _ = await BookingEngine(
                        TenantDatabase(session, context)
                    ).create_booking(
                        first_request,
                        source="admin",
                        public=False,
                        idempotency_key="same-booking-idempotency-key",
                    )
                    assert first.payment_method == "offline"
                    assert replay.payment_method == "offline"
                    first_booking_id = first.id
                    replay_booking_id = replay.id
            second_request = BookingRequest(
                property_id=property_id,
                room_type_id=stay["room_type_id"],
                rate_plan_id=stay["rate_plan_id"],
                check_in=date(2031, 2, 3),
                check_out=date(2031, 2, 4),
                adults=1,
                children=0,
                guest=GuestInput(first_name="Next", last_name="Guest"),
            )
            async with factory() as session:
                async with verified_tenant_transaction(
                    session, user_id=user_id, tenant_id=tenant_id
                ) as context:
                    second, _ = await BookingEngine(
                        TenantDatabase(session, context)
                    ).create_booking(
                        second_request,
                        source="admin",
                        public=False,
                        idempotency_key="adjacent-stay-idempotency-key",
                    )
                    second_booking_id = second.id
            return first_booking_id, (replay_booking_id, second_booking_id)
        finally:
            await engine.dispose()

    first_booking_id, (replay_booking_id, adjacent_booking_id) = asyncio.run(run())
    assert replay_booking_id == first_booking_id
    assert adjacent_booking_id != first_booking_id
