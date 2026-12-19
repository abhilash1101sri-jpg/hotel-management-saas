import asyncio
from uuid import UUID

from sqlalchemy import select, text

from hotel_management.db.models import Tenant
from hotel_management.db.session import get_engine, get_session_factory
from hotel_management.db.tenant import TenantContext, TenantDatabase
from hotel_management.services.booking_engine import BookingEngine


async def expire_all_tenant_holds() -> int:
    factory = get_session_factory()
    async with factory() as session:
        async with session.begin():
            tenant_ids = list(
                await session.scalars(
                    select(Tenant.id).where(Tenant.status == "active").order_by(Tenant.id)
                )
            )

    expired_count = 0
    for tenant_id in tenant_ids:
        async with factory() as session:
            async with session.begin():
                await session.execute(
                    text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                    {"tenant_id": str(tenant_id)},
                )
                database = TenantDatabase(
                    session=session,
                    context=TenantContext(
                        user_id=UUID(int=0),
                        tenant_id=tenant_id,
                        company_id=None,
                    ),
                )
                expired_count += await BookingEngine(database).expire_holds()
    return expired_count


async def main() -> None:
    try:
        expired_count = await expire_all_tenant_holds()
        print(f"Expired {expired_count} booking hold(s).")
    finally:
        await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(main())
