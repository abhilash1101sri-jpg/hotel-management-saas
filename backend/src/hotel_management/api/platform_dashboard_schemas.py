from pydantic import Field

from hotel_management.api.auth_schemas import ApiModel


class PlatformDashboardResponse(ApiModel):
    tenants_total: int = Field(ge=0)
    tenants_active: int = Field(ge=0)
    tenants_suspended: int = Field(ge=0)
    companies_total: int = Field(ge=0)
    companies_active: int = Field(ge=0)
    properties_total: int = Field(ge=0)
    bookings_total: int = Field(ge=0)
    subscriptions_active: int = Field(ge=0)
