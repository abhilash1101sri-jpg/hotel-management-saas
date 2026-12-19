from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from hotel_management.api.booking_schemas import ApiModel


class FrontDeskArrival(ApiModel):
    booking_id: UUID
    booking_code: str
    status: Literal["CONFIRMED", "CHECKED_IN"]
    property_id: UUID
    check_in: date
    check_out: date
    guest_id: UUID
    guest_name: str
    guest_email: str | None
    guest_phone: str | None
    guest_preferred_locale: str | None
    adult_count: int
    child_count: int
    special_requests: str | None
    room_id: UUID
    room_number: str
    room_type_name: str
    housekeeping_status: Literal["ready", "dirty", "cleaning"]
    operational_status: Literal["active", "out_of_service", "maintenance", "retired"]
    total_amount: Decimal
    currency: str


class ArrivalListResponse(ApiModel):
    property_id: UUID
    arrival_date: date
    items: list[FrontDeskArrival]


class FrontDeskCapabilitiesResponse(ApiModel):
    permissions: list[
        Literal[
            "frontdesk.read",
            "frontdesk.manage",
            "housekeeping.read",
            "housekeeping.manage",
            "housekeeping.task.update",
            "maintenance.read",
            "maintenance.manage",
            "maintenance.task.update",
        ]
    ]


class RoomAssignmentOption(ApiModel):
    id: UUID
    room_number: str
    floor_label: str | None
    room_type_name: str
    housekeeping_status: str


class OperationalRoomOption(ApiModel):
    id: UUID
    room_number: str
    floor_label: str | None
    operational_status: Literal["active", "out_of_service", "maintenance", "retired"]
    housekeeping_status: Literal["ready", "dirty", "cleaning"]


class FrontDeskOperationResponse(ApiModel):
    booking_id: UUID
    booking_code: str
    status: str
    room_numbers: list[str]
    housekeeping_task_ids: list[UUID]


class CheckInRequest(ApiModel):
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("notes")
    @classmethod
    def normalize_notes(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class CheckOutRequest(CheckInRequest):
    pass


class RoomAssignmentRequest(ApiModel):
    room_id: UUID


class GuestChargeCreate(ApiModel):
    charge_code: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=Decimal("0"), max_digits=10, decimal_places=3)
    unit_amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)

    @field_validator("charge_code", "description")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This value must not be blank.")
        return value


class GuestChargeResponse(ApiModel):
    id: UUID
    booking_id: UUID
    guest_id: UUID
    charge_code: str
    description: str
    quantity: Decimal
    unit_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    currency: str
    occurred_at: datetime


class AssignStaffRequest(ApiModel):
    user_id: UUID


class StaffOption(ApiModel):
    user_id: UUID
    display_name: str


class HousekeepingTaskCreate(ApiModel):
    property_id: UUID
    room_id: UUID
    priority: Literal["normal", "high", "urgent"] = "normal"
    instructions: str | None = Field(default=None, max_length=2000)

    @field_validator("instructions")
    @classmethod
    def normalize_instructions(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class HousekeepingTaskResponse(ApiModel):
    id: UUID
    property_id: UUID
    room_id: UUID
    room_number: str
    booking_id: UUID | None
    status: Literal["open", "assigned", "in_progress", "completed", "cancelled"]
    priority: Literal["normal", "high", "urgent"]
    instructions: str | None
    assigned_to_user_id: UUID | None
    assigned_to_name: str | None
    created_at: datetime
    completed_at: datetime | None


class HousekeepingStatusRequest(ApiModel):
    status: Literal["in_progress", "completed", "cancelled"]
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class StaffHousekeepingStatusRequest(ApiModel):
    status: Literal["in_progress", "completed"]
    comment: str = Field(min_length=1, max_length=1000)

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("A comment is required.")
        return normalized


class MaintenanceCreate(ApiModel):
    property_id: UUID
    room_id: UUID
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"

    @field_validator("title", "description")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This value must not be blank.")
        return value


class MaintenanceStatusRequest(ApiModel):
    status: Literal["in_progress", "on_hold", "completed", "cancelled"]
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None


class StaffMaintenanceStatusRequest(ApiModel):
    status: Literal["in_progress", "on_hold", "completed"]
    comment: str = Field(min_length=1, max_length=1000)

    @field_validator("comment")
    @classmethod
    def normalize_comment(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("A comment is required.")
        return normalized


class MaintenanceWorkOrderResponse(ApiModel):
    id: UUID
    property_id: UUID
    room_id: UUID
    room_number: str
    title: str
    description: str
    status: Literal["open", "assigned", "in_progress", "on_hold", "completed", "cancelled"]
    priority: Literal["low", "normal", "high", "urgent"]
    assigned_to_user_id: UUID | None
    assigned_to_name: str | None
    created_at: datetime
    completed_at: datetime | None


class StaffTaskResponse(ApiModel):
    task_type: Literal["housekeeping", "maintenance"]
    id: UUID
    property_id: UUID
    property_name: str
    room_number: str
    title: str
    description: str | None
    instructions: str | None
    status: Literal["assigned", "in_progress", "on_hold"]
    priority: Literal["low", "normal", "high", "urgent"]
    created_at: datetime
    completed_at: datetime | None
