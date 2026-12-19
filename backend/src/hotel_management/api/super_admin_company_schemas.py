from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from hotel_management.api.auth_schemas import ApiModel


class PlatformCompanyResponse(ApiModel):
    tenant_id: UUID
    tenant_slug: str
    tenant_status: Literal["active", "suspended", "closed"]
    company_id: UUID
    legal_name: str
    display_name: str
    company_status: Literal["active", "disabled"]
    created_at: datetime


class PlatformCompanyListResponse(ApiModel):
    items: list[PlatformCompanyResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class CompanyStatusUpdateRequest(ApiModel):
    status: Literal["active", "suspended"]
