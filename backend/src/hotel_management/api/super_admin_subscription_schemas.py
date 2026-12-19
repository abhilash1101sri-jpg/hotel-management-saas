from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from hotel_management.api.auth_schemas import ApiModel


class SubscriptionPlanCreateRequest(ApiModel):
    code: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=100)
    currency: str
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    billing_interval: Literal["monthly", "annual"]
    feature_limits: dict[str, int | bool] = Field(max_length=64)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if (
            len(normalized) < 2
            or len(normalized) > 50
            or not normalized[0].isalnum()
            or not normalized[0].isascii()
            or any(
                not character.isascii() or not (character.isalnum() or character == "-")
                for character in normalized
            )
        ):
            raise ValueError("Plan code may contain only lowercase letters, digits, or hyphens.")
        return normalized

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2 or len(normalized) > 100:
            raise ValueError("Plan name must be between 2 and 100 characters.")
        return normalized

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isascii() or not normalized.isalpha():
            raise ValueError("Currency must be a three-letter ISO currency code.")
        return normalized

    @field_validator("feature_limits")
    @classmethod
    def validate_feature_limits(cls, value: dict[str, int | bool]) -> dict[str, int | bool]:
        for key, limit in value.items():
            if not key.strip() or (
                isinstance(limit, int) and not isinstance(limit, bool) and limit < 0
            ):
                raise ValueError("Feature limits must use named, non-negative limits.")
        return value


class SubscriptionPlanStatusRequest(ApiModel):
    is_active: bool


class SubscriptionPlanResponse(ApiModel):
    id: UUID
    code: str
    version: int
    name: str
    currency: str
    price: Decimal
    billing_interval: str
    feature_limits: dict[str, int | bool]
    is_active: bool
    created_at: datetime


class SubscriptionPlanListResponse(ApiModel):
    items: list[SubscriptionPlanResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
