from datetime import date, time
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from hotel_management.api.auth_schemas import ApiModel
from hotel_management.core.validation import normalize_email


class CompanyProfileResponse(ApiModel):
    id: UUID
    legal_name: str
    display_name: str
    tax_identifier: str | None
    billing_email: str | None
    logo_url: str | None
    brand_primary_color: str | None
    brand_accent_color: str | None


class CompanyProfileUpdate(ApiModel):
    legal_name: str | None = Field(default=None, min_length=1, max_length=250)
    display_name: str | None = Field(default=None, min_length=1, max_length=250)
    tax_identifier: str | None = Field(default=None, max_length=250)
    billing_email: str | None = Field(default=None, max_length=320)
    logo_url: str | None = Field(default=None, max_length=2048)
    brand_primary_color: str | None = None
    brand_accent_color: str | None = None

    @field_validator("legal_name", "display_name", "tax_identifier", "billing_email")
    @classmethod
    def strip_optional_strings(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized and value is not None:
            raise ValueError("This value must not be blank.")
        return normalized

    @field_validator("logo_url")
    @classmethod
    def validate_logo_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Logo URL must not be blank.")
        parsed = urlsplit(normalized)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError("Logo URL must be an absolute HTTPS URL.")
        return normalized

    @field_validator("billing_email")
    @classmethod
    def normalize_billing_email(cls, value: str | None) -> str | None:
        return normalize_email(value) if value is not None else None

    @field_validator("brand_primary_color", "brand_accent_color")
    @classmethod
    def validate_brand_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if len(normalized) != 7 or normalized[0] != "#" or any(
            character not in "0123456789ABCDEF" for character in normalized[1:]
        ):
            raise ValueError("Brand colors must use #RRGGBB format.")
        return normalized

    @model_validator(mode="after")
    def require_a_change(self) -> "CompanyProfileUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one company profile field must be provided.")
        if ("legal_name" in self.model_fields_set and self.legal_name is None) or (
            "display_name" in self.model_fields_set and self.display_name is None
        ):
            raise ValueError("Company legal and display names must not be null.")
        return self


class PropertyCreate(ApiModel):
    slug: str = Field(min_length=3, max_length=63)
    name: str = Field(min_length=1, max_length=250)
    timezone: str = Field(min_length=1, max_length=100)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    check_in_time: time = time(15, 0)
    check_out_time: time = time(11, 0)
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    region: str | None = None
    postal_code: str | None = None
    country_code: str | None = Field(default=None, min_length=2, max_length=2)

    @field_validator("slug")
    @classmethod
    def normalize_slug(cls, value: str) -> str:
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
            raise ValueError("Property slug must contain lowercase letters, digits, or hyphens.")
        return normalized

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Property name must not be blank.")
        return normalized

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isascii() or not normalized.isalpha():
            raise ValueError("Currency must be a three-letter ISO code.")
        return normalized

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if len(normalized) != 2 or not normalized.isascii() or not normalized.isalpha():
            raise ValueError("Country code must be a two-letter ISO code.")
        return normalized


class PropertyUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=250)
    timezone: str | None = Field(default=None, min_length=1, max_length=100)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    check_in_time: time | None = None
    check_out_time: time | None = None
    status: Literal["active", "disabled"] | None = None
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    region: str | None = None
    postal_code: str | None = None
    country_code: str | None = Field(default=None, min_length=2, max_length=2)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Property name must not be blank.")
        return normalized

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isascii() or not normalized.isalpha():
            raise ValueError("Currency must be a three-letter ISO code.")
        return normalized

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if len(normalized) != 2 or not normalized.isascii() or not normalized.isalpha():
            raise ValueError("Country code must be a two-letter ISO code.")
        return normalized

    @model_validator(mode="after")
    def require_a_change(self) -> "PropertyUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one property field must be provided.")
        for field in ("name", "timezone", "currency", "check_in_time", "check_out_time", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field.replace('_', ' ')} must not be null.")
        return self


class PropertyResponse(ApiModel):
    id: UUID
    slug: str
    name: str
    timezone: str
    currency: str
    tax_rate: Decimal = Decimal("0")
    check_in_time: time
    check_out_time: time
    status: str
    address_line1: str | None
    address_line2: str | None
    city: str | None
    region: str | None
    postal_code: str | None
    country_code: str | None


class PropertyListResponse(ApiModel):
    items: list[PropertyResponse]


class RoomTypeCreate(ApiModel):
    code: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=250)
    description: str | None = None
    base_occupancy: int = Field(ge=1, le=100)
    max_occupancy: int = Field(ge=1, le=100)

    @field_validator("code", "name")
    @classmethod
    def normalize_code_and_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Room type code and name must not be blank.")
        return normalized

    @model_validator(mode="after")
    def validate_capacity(self) -> "RoomTypeCreate":
        if self.max_occupancy < self.base_occupancy:
            raise ValueError("Maximum occupancy cannot be below base occupancy.")
        return self


class RoomTypeUpdate(ApiModel):
    code: str | None = Field(default=None, min_length=1, max_length=100)
    name: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = None
    base_occupancy: int | None = Field(default=None, ge=1, le=100)
    max_occupancy: int | None = Field(default=None, ge=1, le=100)
    status: Literal["active", "disabled"] | None = None

    @field_validator("code", "name")
    @classmethod
    def normalize_code_and_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Room type code and name must not be blank.")
        return normalized

    @model_validator(mode="after")
    def validate_capacity(self) -> "RoomTypeUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one room type field must be provided.")
        for field in ("code", "name", "base_occupancy", "max_occupancy", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field.replace('_', ' ')} must not be null.")
        if (
            self.base_occupancy is not None
            and self.max_occupancy is not None
            and self.max_occupancy < self.base_occupancy
        ):
            raise ValueError("Maximum occupancy cannot be below base occupancy.")
        return self


class RoomTypeResponse(ApiModel):
    id: UUID
    property_id: UUID
    code: str
    name: str
    description: str | None
    base_occupancy: int
    max_occupancy: int
    status: str


class RoomCreate(ApiModel):
    room_type_id: UUID
    room_number: str = Field(min_length=1, max_length=50)
    floor_label: str | None = Field(default=None, max_length=100)
    operational_status: Literal["active", "out_of_service", "maintenance", "retired"] = "active"
    housekeeping_status: Literal["ready", "dirty", "cleaning"] = "ready"

    @field_validator("room_number")
    @classmethod
    def normalize_room_number(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Room number must not be blank.")
        return normalized


class RoomTypeDashboardItem(ApiModel):
    room_type_id: UUID
    room_type_name: str
    total_rooms: int = Field(ge=0)
    active_rooms: int = Field(ge=0)
    available_rooms: int = Field(ge=0)
    occupied_rooms: int = Field(ge=0)
    reserved_rooms: int = Field(ge=0)
    out_of_service_rooms: int = Field(ge=0)
    maintenance_rooms: int = Field(ge=0)
    dirty_rooms: int = Field(ge=0)
    cleaning_rooms: int = Field(ge=0)
    occupancy_percent: Decimal = Field(ge=0, le=100)


class PropertyRoomTypeDashboardResponse(ApiModel):
    property_id: UUID
    as_of_date: date
    items: list[RoomTypeDashboardItem]


class RoomTypeRevenueItem(ApiModel):
    room_type_id: UUID
    currency: str = Field(min_length=3, max_length=3)
    amount: Decimal


class PropertyRoomTypeRevenueResponse(ApiModel):
    property_id: UUID
    from_date: date
    through_date: date
    items: list[RoomTypeRevenueItem]


class RoomUpdate(ApiModel):
    room_type_id: UUID | None = None
    room_number: str | None = Field(default=None, min_length=1, max_length=50)
    floor_label: str | None = Field(default=None, max_length=100)
    operational_status: Literal["active", "out_of_service", "maintenance", "retired"] | None = None

    @field_validator("room_number")
    @classmethod
    def normalize_room_number(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Room number must not be blank.")
        return normalized

    @model_validator(mode="after")
    def require_a_change(self) -> "RoomUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one room field must be provided.")
        for field in ("room_type_id", "room_number", "operational_status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field.replace('_', ' ')} must not be null.")
        return self


class RoomResponse(ApiModel):
    id: UUID
    property_id: UUID
    room_type_id: UUID
    room_number: str
    floor_label: str | None
    operational_status: str


class FacilityCreate(ApiModel):
    code: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=250)
    description: str | None = None

    @field_validator("code", "name")
    @classmethod
    def normalize_code_and_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Facility code and name must not be blank.")
        return normalized


class FacilityUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=250)
    description: str | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Facility name must not be blank.")
        return normalized

    @model_validator(mode="after")
    def require_a_change(self) -> "FacilityUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one facility field must be provided.")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Facility name must not be null.")
        return self


class FacilityResponse(ApiModel):
    id: UUID
    code: str
    name: str
    description: str | None


class FacilityListResponse(ApiModel):
    items: list[FacilityResponse]


class PropertyFacilityUpdate(ApiModel):
    details: dict[str, str] = Field(default_factory=dict)


class RatePlanCreate(ApiModel):
    room_type_id: UUID
    code: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=250)
    currency: str = Field(min_length=3, max_length=3)
    refundable: bool

    @field_validator("code", "name")
    @classmethod
    def normalize_code_and_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Rate plan code and name must not be blank.")
        return normalized

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isascii() or not normalized.isalpha():
            raise ValueError("Currency must be a three-letter ISO code.")
        return normalized


class RatePlanUpdate(ApiModel):
    name: str | None = Field(default=None, min_length=1, max_length=250)
    refundable: bool | None = None
    status: Literal["active", "disabled"] | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Rate plan name must not be blank.")
        return normalized

    @model_validator(mode="after")
    def require_a_change(self) -> "RatePlanUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one rate plan field must be provided.")
        for field in ("name", "refundable", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field.replace('_', ' ')} must not be null.")
        return self


class RatePlanResponse(ApiModel):
    id: UUID
    room_type_id: UUID
    code: str
    name: str
    currency: str
    refundable: bool
    status: str


class RatePlanListResponse(ApiModel):
    items: list[RatePlanResponse]


class RateCalendarUpdate(ApiModel):
    amount: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)
    minimum_stay: int | None = Field(default=None, ge=1, le=365)
    is_closed: bool = False


class RateCalendarResponse(ApiModel):
    id: UUID
    room_rate_plan_id: UUID
    stay_date: date
    amount: Decimal
    currency: str
    minimum_stay: int | None
    is_closed: bool


class RateCalendarListResponse(ApiModel):
    items: list[RateCalendarResponse]


