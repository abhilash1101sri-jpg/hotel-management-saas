from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.platform_admin_repositories import (
    PlatformDashboardRepository,
    PlatformDashboardStats,
)
from hotel_management.db.tenant import audited_platform_access_transaction


async def get_platform_dashboard(
    session: AsyncSession,
    *,
    user_id: UUID,
    request_id: str | None,
) -> PlatformDashboardStats:
    async with audited_platform_access_transaction(
        session,
        user_id=user_id,
        action="platform.dashboard_viewed",
        request_id=request_id,
        details={"scope": "dashboard_summary"},
    ) as context:
        return await PlatformDashboardRepository(session, context).get_stats()
