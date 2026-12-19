from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AliasChoices, ConfigDict, Field, field_validator

from hotel_management.api.booking_schemas import ApiModel


def _currency(value: str) -> str:
    normalized = value.strip().upper()
    if len(normalized) != 3 or not normalized.isalpha():
        raise ValueError("Currency must be a three-letter ISO code.")
    return normalized


def _required_text(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError("This value must not be blank.")
    return normalized


class FinanceCapabilitiesResponse(ApiModel):
    permissions: list[
        Literal[
            "finance.read",
            "finance.manage",
            "finance.refunds.manage",
            "finance.invoices.manage",
            "finance.expenses.manage",
        ]
    ]


class FinanceResponseModel(ApiModel):
    model_config = ConfigDict(from_attributes=True)


class FinanceGuestOption(FinanceResponseModel):
    id: UUID
    first_name: str
    last_name: str
    email: str | None = Field(validation_alias=AliasChoices("email", "normalized_email"))


class FinanceBookingOption(FinanceResponseModel):
    id: UUID
    guest_id: UUID
    booking_code: str
    status: str
    currency: str
    check_in: date
    check_out: date


class GuestChargeCreate(ApiModel):
    property_id: UUID
    guest_id: UUID
    booking_id: UUID | None = None
    charge_code: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=Decimal("0"), max_digits=10, decimal_places=3)
    unit_amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)

    @field_validator("charge_code", "description")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        return _required_text(value)


class DiscountCreate(ApiModel):
    property_id: UUID
    guest_id: UUID
    booking_id: UUID | None = None
    amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    currency: str
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return _currency(value)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _required_text(value)


class LedgerAdjustmentCreate(DiscountCreate):
    direction: Literal["debit", "credit"]


class PaymentCreate(ApiModel):
    property_id: UUID
    guest_id: UUID
    booking_id: UUID | None = None
    invoice_id: UUID | None = None
    amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    currency: str
    reference: str | None = Field(default=None, max_length=255)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return _currency(value)

    @field_validator("reference")
    @classmethod
    def normalize_reference(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class OnlineCheckoutCreate(ApiModel):
    property_id: UUID
    guest_id: UUID
    booking_id: UUID | None = None
    invoice_id: UUID | None = None
    amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    currency: str

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return _currency(value)


class OnlineCheckoutResponse(ApiModel):
    payment_id: UUID
    checkout_url: str
    session_id: str


class RefundCreate(ApiModel):
    amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _required_text(value)


class ReasonRequest(ApiModel):
    reason: str = Field(min_length=3, max_length=1000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _required_text(value)


class InvoiceCreate(ApiModel):
    property_id: UUID
    guest_id: UUID
    booking_id: UUID | None = None
    currency: str
    due_at: datetime | None = None

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return _currency(value)


class ExpenseCategoryCreate(ApiModel):
    code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)

    @field_validator("code", "name")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        return _required_text(value)


class ExpenseCreate(ApiModel):
    property_id: UUID
    category_id: UUID
    description: str = Field(min_length=1, max_length=1000)
    amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    currency: str
    expense_date: date
    vendor_name: str | None = Field(default=None, max_length=500)
    reference: str | None = Field(default=None, max_length=255)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return _currency(value)

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return _required_text(value)

    @field_validator("vendor_name", "reference")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class LedgerEntryResponse(FinanceResponseModel):
    id: UUID
    property_id: UUID
    guest_id: UUID
    booking_id: UUID | None
    entry_type: str
    side: str
    amount: Decimal
    currency: str
    description: str
    reason: str | None
    occurred_at: datetime
    posted_at: datetime
    reversal_of_entry_id: UUID | None


class GuestLedgerResponse(ApiModel):
    guest_id: UUID
    currency: str
    debit_total: Decimal
    credit_total: Decimal
    balance: Decimal
    items: list[LedgerEntryResponse]


class GuestChargeResponse(FinanceResponseModel):
    id: UUID
    property_id: UUID
    guest_id: UUID
    booking_id: UUID | None
    charge_code: str
    description: str
    quantity: Decimal
    unit_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    tax_rate_snapshot: Decimal
    currency: str
    occurred_at: datetime


class PaymentResponse(FinanceResponseModel):
    id: UUID
    guest_id: UUID
    booking_id: UUID | None
    invoice_id: UUID | None
    provider: str
    provider_reference: str | None
    amount: Decimal
    currency: str
    status: str
    paid_at: datetime | None


class RefundResponse(FinanceResponseModel):
    id: UUID
    payment_id: UUID
    amount: Decimal
    currency: str
    status: str
    reason: str | None
    refunded_at: datetime | None


class InvoiceResponse(FinanceResponseModel):
    id: UUID
    property_id: UUID
    guest_id: UUID
    booking_id: UUID | None
    invoice_number: str
    status: str
    issued_at: datetime | None
    due_at: datetime | None
    currency: str
    subtotal: Decimal
    tax_total: Decimal
    total: Decimal


class InvoiceItemResponse(FinanceResponseModel):
    id: UUID
    line_number: int
    description: str
    quantity: Decimal
    unit_amount: Decimal
    tax_amount: Decimal
    currency: str
    entry_type: str | None
    is_credit: bool


class InvoiceDetailResponse(InvoiceResponse):
    items: list[InvoiceItemResponse]


class ExpenseCategoryResponse(FinanceResponseModel):
    id: UUID
    code: str
    name: str
    is_active: bool


class ExpenseResponse(FinanceResponseModel):
    id: UUID
    property_id: UUID
    category_id: UUID
    description: str
    amount: Decimal
    currency: str
    expense_date: date
    vendor_name: str | None
    reference: str | None
    status: str
    reversal_of_expense_id: UUID | None


class FinanceReportRow(ApiModel):
    currency: str
    room_charges: Decimal
    additional_services: Decimal
    taxes: Decimal
    discounts: Decimal
    payments: Decimal
    refunds: Decimal
    adjustments_debit: Decimal
    adjustments_credit: Decimal
    receivable_balance: Decimal
    property_expenses: Decimal


class FinanceReportResponse(ApiModel):
    property_id: UUID
    from_date: date
    through_date: date
    rows: list[FinanceReportRow]


class PaymentWebhookPayload(ApiModel):
    tenant_id: UUID
    provider: str = Field(min_length=1, max_length=100)
    event_id: str = Field(min_length=1, max_length=255)
    event_type: Literal["payment.succeeded", "payment.failed"]
    provider_reference: str = Field(min_length=1, max_length=255)
    amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    currency: str

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return _currency(value)
