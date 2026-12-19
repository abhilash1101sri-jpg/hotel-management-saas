from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError

from hotel_management.api.auth import _require_csrf, _settings, _validate_origin
from hotel_management.api.company_admin_schemas import (
    CompanyProfileResponse,
    CompanyProfileUpdate,
    FacilityCreate,
    FacilityListResponse,
    FacilityResponse,
    FacilityUpdate,
    PropertyCreate,
    PropertyFacilityUpdate,
    PropertyListResponse,
    PropertyResponse,
    PropertyRoomTypeDashboardResponse,
    PropertyRoomTypeRevenueResponse,
    PropertyUpdate,
    RateCalendarListResponse,
    RateCalendarResponse,
    RateCalendarUpdate,
    RatePlanCreate,
    RatePlanListResponse,
    RatePlanResponse,
    RatePlanUpdate,
    RoomCreate,
    RoomResponse,
    RoomTypeCreate,
    RoomTypeResponse,
    RoomTypeUpdate,
    RoomUpdate,
)
from hotel_management.api.dependencies import get_tenant_database, require_permission
from hotel_management.db.models import (
    Company,
    Facility,
    Property,
    Room,
    RoomRateCalendar,
    RoomRatePlan,
    RoomType,
)
from hotel_management.db.tenant import TenantDatabase
from hotel_management.services.company_admin import (
    CompanyAdminService,
    InvalidPropertyTimezone,
    InvalidRoomTypeCapacity,
)

router = APIRouter(prefix="/api/v1/company-admin", tags=["company administration"])


def _service(database: TenantDatabase) -> CompanyAdminService:
    return CompanyAdminService(database)


def _require_mutation(request: Request) -> None:
    settings = _settings(request)
    _validate_origin(request, settings)
    _require_csrf(request, settings)


def _raise_conflict(error: IntegrityError) -> None:
    original = error.orig
    diagnostic = getattr(original, "diag", None)
    constraint = getattr(diagnostic, "constraint_name", None) or getattr(
        original, "constraint_name", None
    )
    if constraint in {
        "uq_properties_tenant_slug",
        "uq_room_types_property_code",
        "uq_rooms_property_number",
        "uq_facilities_tenant_code",
        "uq_room_rate_plans_code",
        "uq_room_rate_calendar_plan_date",
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A record with the same unique key already exists.",
        ) from error
    raise error


def _company_response(company: Company) -> CompanyProfileResponse:
    return CompanyProfileResponse(
        id=company.id,
        legal_name=company.legal_name,
        display_name=company.display_name,
        tax_identifier=company.tax_identifier,
        billing_email=company.billing_email,
        logo_url=company.logo_url,
        brand_primary_color=company.brand_primary_color,
        brand_accent_color=company.brand_accent_color,
    )


def _property_response(property_record: Property) -> PropertyResponse:
    return PropertyResponse(
        id=property_record.id,
        slug=property_record.slug,
        name=property_record.name,
        timezone=property_record.timezone,
        currency=property_record.currency,
        tax_rate=property_record.tax_rate,
        check_in_time=property_record.check_in_time,
        check_out_time=property_record.check_out_time,
        status=property_record.status,
        address_line1=property_record.address_line1,
        address_line2=property_record.address_line2,
        city=property_record.city,
        region=property_record.region,
        postal_code=property_record.postal_code,
        country_code=property_record.country_code,
    )


def _room_type_response(room_type: RoomType) -> RoomTypeResponse:
    return RoomTypeResponse(
        id=room_type.id,
        property_id=room_type.property_id,
        code=room_type.code,
        name=room_type.name,
        description=room_type.description,
        base_occupancy=room_type.base_occupancy,
        max_occupancy=room_type.max_occupancy,
        status=room_type.status,
    )


def _room_response(room: Room) -> RoomResponse:
    return RoomResponse(
        id=room.id,
        property_id=room.property_id,
        room_type_id=room.room_type_id,
        room_number=room.room_number,
        floor_label=room.floor_label,
        operational_status=room.operational_status,
    )


def _facility_response(facility: Facility) -> FacilityResponse:
    return FacilityResponse(
        id=facility.id,
        code=facility.code,
        name=facility.name,
        description=facility.description,
    )


def _rate_plan_response(rate_plan: RoomRatePlan) -> RatePlanResponse:
    return RatePlanResponse(
        id=rate_plan.id,
        room_type_id=rate_plan.room_type_id,
        code=rate_plan.code,
        name=rate_plan.name,
        currency=rate_plan.currency,
        refundable=rate_plan.refundable,
        status=rate_plan.status,
    )


def _calendar_response(calendar: RoomRateCalendar) -> RateCalendarResponse:
    return RateCalendarResponse(
        id=calendar.id,
        room_rate_plan_id=calendar.room_rate_plan_id,
        stay_date=calendar.stay_date,
        amount=calendar.amount,
        currency=calendar.currency,
        minimum_stay=calendar.minimum_stay,
        is_closed=calendar.is_closed,
    )


@router.get("/company", response_model=CompanyProfileResponse)
async def company_profile(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("company.profile.read"))],
) -> CompanyProfileResponse:
    company = await _service(database).get_company()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    return _company_response(company)


@router.patch("/company", response_model=CompanyProfileResponse)
async def update_company_profile(
    payload: CompanyProfileUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("company.profile.manage"))],
) -> CompanyProfileResponse:
    _require_mutation(request)
    company = await _service(database).update_company(payload.model_dump(exclude_unset=True))
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found.")
    return _company_response(company)


@router.get("/properties", response_model=PropertyListResponse)
async def list_properties(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("properties.read"))],
) -> PropertyListResponse:
    properties = await _service(database).list_properties()
    return PropertyListResponse(items=[_property_response(item) for item in properties])


@router.post(
    "/properties",
    response_model=PropertyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_property(
    payload: PropertyCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("properties.manage"))],
) -> PropertyResponse:
    _require_mutation(request)
    try:
        property_record = await _service(database).create_property(payload.model_dump())
    except InvalidPropertyTimezone as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The property timezone must be a valid IANA timezone.",
        ) from exc
    except IntegrityError as exc:
        _raise_conflict(exc)
    return _property_response(property_record)


@router.get("/properties/{property_id}", response_model=PropertyResponse)
async def get_property(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("properties.read"))],
) -> PropertyResponse:
    property_record = await _service(database).get_property(property_id)
    if property_record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return _property_response(property_record)


@router.patch("/properties/{property_id}", response_model=PropertyResponse)
async def update_property(
    property_id: UUID,
    payload: PropertyUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("properties.manage"))],
) -> PropertyResponse:
    _require_mutation(request)
    try:
        property_record = await _service(database).update_property(
            property_id, payload.model_dump(exclude_unset=True)
        )
    except InvalidPropertyTimezone as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The property timezone must be a valid IANA timezone.",
        ) from exc
    if property_record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return _property_response(property_record)


@router.get(
    "/properties/{property_id}/room-types",
    response_model=list[RoomTypeResponse],
)
async def list_room_types(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.read"))],
) -> list[RoomTypeResponse]:
    service = _service(database)
    if await service.get_property(property_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return [_room_type_response(item) for item in await service.list_room_types(property_id)]


@router.post(
    "/properties/{property_id}/room-types",
    response_model=RoomTypeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_room_type(
    property_id: UUID,
    payload: RoomTypeCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.manage"))],
) -> RoomTypeResponse:
    _require_mutation(request)
    try:
        room_type = await _service(database).create_room_type(
            property_id, payload.model_dump()
        )
    except IntegrityError as exc:
        _raise_conflict(exc)
    if room_type is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return _room_type_response(room_type)


@router.patch(
    "/properties/{property_id}/room-types/{room_type_id}",
    response_model=RoomTypeResponse,
)
async def update_room_type(
    property_id: UUID,
    room_type_id: UUID,
    payload: RoomTypeUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.manage"))],
) -> RoomTypeResponse:
    _require_mutation(request)
    try:
        room_type = await _service(database).update_room_type(
            property_id, room_type_id, payload.model_dump(exclude_unset=True)
        )
    except InvalidRoomTypeCapacity as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Maximum occupancy cannot be below base occupancy.",
        ) from exc
    except IntegrityError as exc:
        _raise_conflict(exc)
    if room_type is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room type not found.")
    return _room_type_response(room_type)


@router.get("/properties/{property_id}/rooms", response_model=list[RoomResponse])
async def list_rooms(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.read"))],
) -> list[RoomResponse]:
    service = _service(database)
    if await service.get_property(property_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return [_room_response(item) for item in await service.list_rooms(property_id)]


@router.get(
    "/properties/{property_id}/room-type-dashboard",
    response_model=PropertyRoomTypeDashboardResponse,
)
async def property_room_type_dashboard(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.read"))],
) -> PropertyRoomTypeDashboardResponse:
    result = await _service(database).room_type_dashboard(property_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return PropertyRoomTypeDashboardResponse(**result)


@router.get(
    "/properties/{property_id}/room-type-revenue",
    response_model=PropertyRoomTypeRevenueResponse,
)
async def property_room_type_revenue(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
) -> PropertyRoomTypeRevenueResponse:
    result = await _service(database).room_type_revenue(property_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return PropertyRoomTypeRevenueResponse(**result)


@router.post(
    "/properties/{property_id}/rooms",
    response_model=RoomResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_room(
    property_id: UUID,
    payload: RoomCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.manage"))],
) -> RoomResponse:
    _require_mutation(request)
    try:
        room = await _service(database).create_room(property_id, payload.model_dump())
    except IntegrityError as exc:
        _raise_conflict(exc)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property or room type not found for this tenant and property.",
        )
    return _room_response(room)


@router.patch(
    "/properties/{property_id}/rooms/{room_id}",
    response_model=RoomResponse,
)
async def update_room(
    property_id: UUID,
    room_id: UUID,
    payload: RoomUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.manage"))],
) -> RoomResponse:
    _require_mutation(request)
    try:
        room = await _service(database).update_room(
            property_id, room_id, payload.model_dump(exclude_unset=True)
        )
    except IntegrityError as exc:
        _raise_conflict(exc)
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room or room type not found for this tenant and property.",
        )
    return _room_response(room)


@router.get("/facilities", response_model=FacilityListResponse)
async def list_facilities(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.read"))],
) -> FacilityListResponse:
    facilities = await _service(database).list_facilities()
    return FacilityListResponse(items=[_facility_response(item) for item in facilities])


@router.post(
    "/facilities",
    response_model=FacilityResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_facility(
    payload: FacilityCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("facilities.manage"))],
) -> FacilityResponse:
    _require_mutation(request)
    try:
        facility = await _service(database).create_facility(payload.model_dump())
    except IntegrityError as exc:
        _raise_conflict(exc)
    return _facility_response(facility)


@router.patch("/facilities/{facility_id}", response_model=FacilityResponse)
async def update_facility(
    facility_id: UUID,
    payload: FacilityUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("facilities.manage"))],
) -> FacilityResponse:
    _require_mutation(request)
    facility = await _service(database).update_facility(
        facility_id, payload.model_dump(exclude_unset=True)
    )
    if facility is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facility not found.")
    return _facility_response(facility)


@router.get(
    "/properties/{property_id}/facilities",
    response_model=list[dict[str, object]],
)
async def list_property_facilities(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.read"))],
) -> list[dict[str, object]]:
    service = _service(database)
    if await service.get_property(property_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")
    return [
        {"facility": _facility_response(facility), "details": details}
        for facility, details in await service.list_property_facilities(property_id)
    ]


@router.put(
    "/properties/{property_id}/facilities/{facility_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def assign_facility(
    property_id: UUID,
    facility_id: UUID,
    payload: PropertyFacilityUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("facilities.manage"))],
) -> Response:
    _require_mutation(request)
    if not await _service(database).assign_facility(
        property_id, facility_id, payload.details
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property or facility not found for this tenant.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/properties/{property_id}/facilities/{facility_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unassign_facility(
    property_id: UUID,
    facility_id: UUID,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("facilities.manage"))],
) -> Response:
    _require_mutation(request)
    if not await _service(database).unassign_facility(property_id, facility_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property facility assignment not found for this tenant.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/rate-plans", response_model=RatePlanListResponse)
async def list_rate_plans(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.read"))],
) -> RatePlanListResponse:
    plans = await _service(database).list_rate_plans()
    return RatePlanListResponse(items=[_rate_plan_response(item) for item in plans])


@router.post(
    "/rate-plans",
    response_model=RatePlanResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_rate_plan(
    payload: RatePlanCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("rates.manage"))],
) -> RatePlanResponse:
    _require_mutation(request)
    try:
        rate_plan = await _service(database).create_rate_plan(payload.model_dump())
    except IntegrityError as exc:
        _raise_conflict(exc)
    if rate_plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room type not found.")
    return _rate_plan_response(rate_plan)


@router.patch("/rate-plans/{rate_plan_id}", response_model=RatePlanResponse)
async def update_rate_plan(
    rate_plan_id: UUID,
    payload: RatePlanUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("rates.manage"))],
) -> RatePlanResponse:
    _require_mutation(request)
    rate_plan = await _service(database).update_rate_plan(
        rate_plan_id, payload.model_dump(exclude_unset=True)
    )
    if rate_plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rate plan not found.")
    return _rate_plan_response(rate_plan)


@router.get(
    "/rate-plans/{rate_plan_id}/calendar",
    response_model=RateCalendarListResponse,
)
async def list_rate_calendar(
    rate_plan_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("inventory.read"))],
) -> RateCalendarListResponse:
    calendar = await _service(database).list_rate_calendar(rate_plan_id)
    if calendar is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rate plan not found.")
    return RateCalendarListResponse(items=[_calendar_response(item) for item in calendar])


@router.put(
    "/rate-plans/{rate_plan_id}/calendar/{stay_date}",
    response_model=RateCalendarResponse,
)
async def set_rate_calendar(
    rate_plan_id: UUID,
    stay_date: date,
    payload: RateCalendarUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("rates.manage"))],
) -> RateCalendarResponse:
    _require_mutation(request)
    try:
        calendar = await _service(database).set_rate_calendar(
            rate_plan_id, stay_date, payload.model_dump()
        )
    except IntegrityError as exc:
        _raise_conflict(exc)
    if calendar is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rate plan not found.")
    return _calendar_response(calendar)
