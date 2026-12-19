from typing import Literal
from uuid import UUID

from pydantic import Field, SecretStr, field_validator

from hotel_management.api.auth_schemas import ApiModel
from hotel_management.core.validation import normalize_email

TenantRoleCode = Literal[
    "tenant_staff",
    "housekeeping_staff",
    "housekeeping_manager",
    "maintenance_staff",
    "maintenance_manager",
]


class ProvisionTenantRequest(ApiModel):
    tenant_slug: str = Field(min_length=3, max_length=63)
    legal_name: str = Field(min_length=1, max_length=250)
    display_name: str = Field(min_length=1, max_length=250)
    owner_email: str = Field(min_length=3, max_length=320)
    owner_display_name: str = Field(min_length=1, max_length=200)
    temporary_password: SecretStr = Field(min_length=12, max_length=1024)

    @field_validator("tenant_slug")
    @classmethod
    def normalize_tenant_slug(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if (
            not normalized
            or not normalized[0].isascii()
            or not normalized[0].isalnum()
            or not normalized[-1].isascii()
            or not normalized[-1].isalnum()
            or any(
                not character.isascii() or not (character.isalnum() or character == "-")
                for character in normalized
            )
        ):
            raise ValueError("Tenant slug must contain lowercase letters, digits, or hyphens.")
        return normalized

    @field_validator("legal_name", "display_name")
    @classmethod
    def normalize_company_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Company names must not be blank.")
        return normalized

    @field_validator("owner_email")
    @classmethod
    def normalize_owner_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("owner_display_name")
    @classmethod
    def normalize_owner_display_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("The owner display name must not be blank.")
        return normalized


class AddTenantMemberRequest(ApiModel):
    email: str = Field(min_length=3, max_length=320)
    role_code: TenantRoleCode = "tenant_staff"

    @field_validator("email")
    @classmethod
    def normalize_member_email(cls, value: str) -> str:
        return normalize_email(value)


class CreateTenantStaffAccountRequest(ApiModel):
    display_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    temporary_password: SecretStr = Field(min_length=12, max_length=1024)
    role_code: TenantRoleCode = "tenant_staff"

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("The staff display name must not be blank.")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_staff_email(cls, value: str) -> str:
        return normalize_email(value)


class AssignTenantMemberRoleRequest(ApiModel):
    role_code: TenantRoleCode


class TenantProvisionedResponse(ApiModel):
    tenant_id: UUID
    tenant_slug: str
    company_id: UUID
    owner_user_id: UUID


class TenantMemberResponse(ApiModel):
    membership_id: UUID
    user_id: UUID
    email: str
    display_name: str
    status: str
    role_code: str | None


class TenantMemberListResponse(ApiModel):
    members: list[TenantMemberResponse]
