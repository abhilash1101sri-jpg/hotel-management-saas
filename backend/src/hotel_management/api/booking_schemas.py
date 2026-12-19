from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from hotel_management.api.auth_schemas import ApiModel
from hotel_management.core.validation import normalize_email


class GuestInput(ApiModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=100)

    @field_validator("first_name", "last_name")
    @classmethod
    def normalize_names(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Guest names must not be blank.")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_guest_email(cls, value: str | None) -> str | None:
        return normalize_email(value) if value else None

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class BookingRequest(ApiModel):
    property_id: UUID
    room_type_id: UUID
    rate_plan_id: UUID
    check_in: date
    check_out: date
    adults: int = Field(ge=1, le=100)
    children: int = Field(default=0, ge=0, le=100)
    guest: GuestInput
    promotion_code: str | None = Field(default=None, max_length=80)
    special_requests: str | None = Field(default=None, max_length=2000)
    payment_method: Literal["offline"] | None = None

    @model_validator(mode="after")
    def validate_stay(self) -> "BookingRequest":
        if self.check_out <= self.check_in:
            raise ValueError("Check-out must be later than check-in.")
        return self

    @field_validator("promotion_code")
    @classmethod
    def normalize_promotion_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None

    @field_validator("special_requests")
    @classmethod
    def normalize_special_requests(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class AdminBookingRequest(BookingRequest):
    source: Literal["admin", "walk_in", "phone"] = "admin"
    initial_status: Literal["pending", "confirmed"] = "confirmed"


class AvailabilityRequest(ApiModel):
    property_id: UUID
    room_type_id: UUID | None = None
    check_in: date
    check_out: date
    adults: int = Field(ge=1, le=100)
    children: int = Field(default=0, ge=0, le=100)
    promotion_code: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def validate_stay(self) -> "AvailabilityRequest":
        if self.check_out <= self.check_in:
            raise ValueError("Check-out must be later than check-in.")
        return self

    @field_validator("promotion_code")
    @classmethod
    def normalize_promotion_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None


class RateOption(ApiModel):
    rate_plan_id: UUID
    rate_plan_name: str
    room_type_id: UUID
    room_type_name: str
    available_rooms: int = Field(ge=0)
    currency: str
    room_amount: Decimal = Field(ge=Decimal("0"))
    tax_amount: Decimal = Field(ge=Decimal("0"))
    discount_amount: Decimal = Field(ge=Decimal("0"))
    total_amount: Decimal = Field(ge=Decimal("0"))


class AvailabilityResponse(ApiModel):
    property_id: UUID
    check_in: date
    check_out: date
    options: list[RateOption]


class PublicBookingProperty(ApiModel):
    property_id: UUID
    property_name: str
    currency: str
    room_type_id: UUID
    room_type_name: str
    max_occupancy: int
    rate_plan_id: UUID
    rate_plan_name: str


class BookingResponse(ApiModel):
    id: UUID
    booking_code: str
    property_id: UUID
    guest_id: UUID
    guest_name: str
    guest_email: str | None
    status: Literal[
        "HELD",
        "PENDING",
        "CONFIRMED",
        "CHECKED_IN",
        "CHECKED_OUT",
        "CANCELLED",
        "EXPIRED",
        "NO_SHOW",
    ]
    source: str
    payment_method: Literal["offline"] | None
    check_in: date
    check_out: date
    adults: int
    children: int
    currency: str
    room_amount: Decimal
    tax_amount: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    promotion_code: str | None
    hold_expires_at: datetime | None
    created_at: datetime


class PublicBookingCreated(ApiModel):
    booking: BookingResponse
    confirmation_token: str


class PublicConfirmationRequest(ApiModel):
    confirmation_token: str = Field(min_length=32, max_length=128)


class BookingTransitionRequest(ApiModel):
    status: Literal[
        "pending",
        "confirmed",
        "checked_in",
        "checked_out",
        "cancelled",
        "expired",
        "no_show",
    ]
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, value: str) -> str:
        return value.casefold() if isinstance(value, str) else value


class TaxRateUpdate(ApiModel):
    tax_rate: Decimal = Field(ge=Decimal("0"), le=Decimal("100"), max_digits=5, decimal_places=2)


class BookingListResponse(ApiModel):
    items: list[BookingResponse]


class BookingStatusHistoryResponse(ApiModel):
    sequence_no: int
    from_status: str | None
    to_status: str
    changed_at: datetime
    actor_user_id: UUID | None
    reason: str | None


class BookingFinancialEventResponse(ApiModel):
    id: UUID
    event_type: Literal["payment", "refund"]
    amount: Decimal
    currency: str
    provider: str
    provider_reference: str | None
    status: str
    occurred_at: datetime
    reason: str | None


class BookingHistoryResponse(ApiModel):
    booking: BookingResponse
    history: list[BookingStatusHistoryResponse]
    payment_history: list[BookingFinancialEventResponse]
    paid_total: Decimal
    outstanding_balance: Decimal


class PromotionCreate(ApiModel):
    property_id: UUID
    code: str = Field(min_length=1, max_length=80)
    discount_type: Literal["percentage", "fixed"]
    discount_value: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Promotion code must not be blank.")
        return normalized

    @model_validator(mode="after")
    def validate_percentage(self) -> "PromotionCreate":
        if self.discount_type == "percentage" and self.discount_value > 100:
            raise ValueError("Percentage discounts cannot exceed 100.")
        return self


class PromotionUpdate(ApiModel):
    status: Literal["active", "disabled"]


class PromotionResponse(ApiModel):
    id: UUID
    property_id: UUID
    code: str
    discount_type: str
    discount_value: Decimal
    status: str


class OfflinePaymentRequest(ApiModel):
    amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    reference: str | None = Field(default=None, max_length=200)


class PaymentResponse(ApiModel):
    id: UUID
    booking_id: UUID
    amount: Decimal
    currency: str
    provider: str
    provider_reference: str | None
    status: str
    paid_at: datetime | None
