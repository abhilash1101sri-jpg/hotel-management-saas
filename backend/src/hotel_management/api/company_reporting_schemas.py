from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import Field, model_validator

from hotel_management.api.booking_schemas import ApiModel


class CompanyReportCapabilitiesResponse(ApiModel):
    report_types: list[str]


class CompanyReportResponse(ApiModel):
    report_type: str
    items: list[dict[str, Any]]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    from_date: date
    through_date: date


class ReportExportRequest(ApiModel):
    property_id: UUID | None = None
    from_date: date
    through_date: date

    @model_validator(mode="after")
    def validate_period(self) -> "ReportExportRequest":
        if self.through_date < self.from_date:
            raise ValueError("throughDate must not precede fromDate.")
        if (self.through_date - self.from_date).days > 365:
            raise ValueError("Report date range cannot exceed 366 days.")
        return self


class ReportJobResponse(ApiModel):
    id: UUID
    report_type: str
    status: str
    created_at: datetime
    expires_at: datetime | None
    error_message: str | None = None
