from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.dependencies import get_authenticated_user_id
from hotel_management.api.platform_dashboard_schemas import PlatformDashboardResponse
from hotel_management.db.session import get_db_session
from hotel_management.db.tenant import PlatformAdminRequired
from hotel_management.services.platform_dashboard import get_platform_dashboard

router = APIRouter(prefix="/api/v1/super-admin", tags=["super admin"])


@router.get("/dashboard", response_model=PlatformDashboardResponse)
async def platform_dashboard(
    response: Response,
    user_id: Annotated[UUID, Depends(get_authenticated_user_id)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request_id: Annotated[str | None, Header(alias="X-Request-ID", max_length=128)] = None,
) -> PlatformDashboardResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        stats = await get_platform_dashboard(
            session,
            user_id=user_id,
            request_id=request_id,
        )
    except PlatformAdminRequired as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator access is required.",
        ) from exc

    return PlatformDashboardResponse(
        tenants_total=stats.tenants_total,
        tenants_active=stats.tenants_active,
        tenants_suspended=stats.tenants_suspended,
        companies_total=stats.companies_total,
        companies_active=stats.companies_active,
        properties_total=stats.properties_total,
        bookings_total=stats.bookings_total,
        subscriptions_active=stats.subscriptions_active,
    )
