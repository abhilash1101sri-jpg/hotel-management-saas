from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from hotel_management.api.auth_schemas import ApiModel


class TenantUsageResponse(ApiModel):
    tenant_id: UUID
    tenant_slug: str
    tenant_status: Literal["active", "suspended", "closed"]
    company_count: int = Field(ge=0)
    property_count: int = Field(ge=0)
    booking_count: int = Field(ge=0)
    active_subscription_count: int = Field(ge=0)


class TenantUsageListResponse(ApiModel):
    items: list[TenantUsageResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class PlatformCountResponse(ApiModel):
    key: str
    count: int = Field(ge=0)


class PlatformReportResponse(ApiModel):
    tenant_count: int = Field(ge=0)
    active_tenant_count: int = Field(ge=0)
    company_count: int = Field(ge=0)
    active_company_count: int = Field(ge=0)
    suspended_company_count: int = Field(ge=0)
    property_count: int = Field(ge=0)
    room_count: int = Field(ge=0)
    guest_count: int = Field(ge=0)
    booking_count: int = Field(ge=0)
    subscription_count: int = Field(ge=0)
    bookings_by_status: list[PlatformCountResponse]
    subscriptions_by_status: list[PlatformCountResponse]


class PlatformAuditEventResponse(ApiModel):
    id: UUID
    user_id: UUID | None
    action: str
    request_id: str | None
    details: dict[str, object]
    occurred_at: datetime


class PlatformAuditEventListResponse(ApiModel):
    items: list[PlatformAuditEventResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
