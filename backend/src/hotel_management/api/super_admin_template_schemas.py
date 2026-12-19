from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, field_validator

from hotel_management.api.auth_schemas import ApiModel

WebsiteSection = Literal[
    "hero", "about", "rooms", "amenities", "gallery", "location", "contact", "booking"
]


class WebsiteTemplateDefinition(ApiModel):
    layout: Literal["classic", "modern", "boutique", "resort"]
    sections: list[WebsiteSection] = Field(min_length=1, max_length=8)
    content_schema: dict[str, Any] | None = None

    @field_validator("sections")
    @classmethod
    def require_unique_sections(cls, value: list[WebsiteSection]) -> list[WebsiteSection]:
        if len(set(value)) != len(value):
            raise ValueError("Website template sections must be unique.")
        return value


class WebsiteTemplateCreateRequest(ApiModel):
    code: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=100)
    template_schema: WebsiteTemplateDefinition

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
            raise ValueError(
                "Template code may contain only lowercase letters, digits, or hyphens."
            )
        return normalized

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2 or len(normalized) > 100:
            raise ValueError("Template name must be between 2 and 100 characters.")
        return normalized


class WebsiteTemplateStatusRequest(ApiModel):
    is_active: bool


class WebsiteTemplateResponse(ApiModel):
    id: UUID
    code: str
    version: int
    name: str
    template_schema: dict[str, Any]
    is_active: bool
    created_at: datetime


class WebsiteTemplateListResponse(ApiModel):
    items: list[WebsiteTemplateResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
