from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from hotel_management.core.validation import normalize_email


def _to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(part.capitalize() for part in rest)


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=_to_camel, populate_by_name=True)


class LoginRequest(ApiModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return normalize_email(value)


class SelectTenantRequest(ApiModel):
    tenant_id: UUID


class ForgotPasswordRequest(ApiModel):
    email: str = Field(min_length=3, max_length=320)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return normalize_email(value)


class ResetPasswordRequest(ApiModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=1024)


class ChangePasswordRequest(ApiModel):
    current_password: SecretStr = Field(min_length=1, max_length=1024)
    new_password: SecretStr = Field(min_length=12, max_length=1024)


class MembershipResponse(ApiModel):
    tenant_id: UUID
    tenant_slug: str
    company_id: UUID
    company_name: str


class AuthenticatedUserResponse(ApiModel):
    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
        from_attributes=True,
    )

    id: UUID
    email: str
    display_name: str


class LoginResponse(ApiModel):
    user: AuthenticatedUserResponse
    memberships: list[MembershipResponse]
    selected_tenant_id: UUID | None
    is_platform_admin: bool = False
    must_change_password: bool = False


class MeResponse(LoginResponse):
    pass


class MessageResponse(ApiModel):
    message: str
