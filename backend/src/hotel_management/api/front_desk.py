from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status

from hotel_management.api.booking_schemas import ApiModel
from hotel_management.api.company_admin import _require_mutation
from hotel_management.api.dependencies import (
    get_tenant_database,
    require_any_permission,
    require_permission,
)
from hotel_management.api.front_desk_schemas import (
    ArrivalListResponse,
    AssignStaffRequest,
    CheckInRequest,
    CheckOutRequest,
    FrontDeskArrival,
    FrontDeskCapabilitiesResponse,
    FrontDeskOperationResponse,
    GuestChargeCreate,
    GuestChargeResponse,
    HousekeepingStatusRequest,
    HousekeepingTaskCreate,
    HousekeepingTaskResponse,
    MaintenanceCreate,
    MaintenanceStatusRequest,
    MaintenanceWorkOrderResponse,
    OperationalRoomOption,
    RoomAssignmentOption,
    RoomAssignmentRequest,
    StaffHousekeepingStatusRequest,
    StaffMaintenanceStatusRequest,
    StaffOption,
    StaffTaskResponse,
)
from hotel_management.db.models import GuestCharge
from hotel_management.db.tenant import TenantDatabase
from hotel_management.services.front_desk import (
    FrontDeskAssigneeNotAllowed,
    FrontDeskConflict,
    FrontDeskIdempotencyConflict,
    FrontDeskNotFound,
    FrontDeskRoomNotReady,
    FrontDeskService,
)

router = APIRouter(
    prefix="/api/v1/company-admin/front-desk",
    tags=["front desk operations"],
)


class ChargeListResponse(ApiModel):
    items: list[GuestChargeResponse]


def _service(database: TenantDatabase) -> FrontDeskService:
    return FrontDeskService(database)


def _raise_front_desk_error(error: Exception) -> None:
    if isinstance(error, FrontDeskNotFound):
        raise HTTPException(status_code=404, detail="Front-desk record not found.") from error
    if isinstance(error, FrontDeskRoomNotReady):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, FrontDeskConflict):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, FrontDeskIdempotencyConflict):
        raise HTTPException(
            status_code=409,
            detail="This idempotency key was already used with different charge data.",
        ) from error
    if isinstance(error, FrontDeskAssigneeNotAllowed):
        raise HTTPException(
            status_code=422,
            detail="The selected assignee is not active or lacks the required team permission.",
        ) from error
    raise error


def _charge_response(charge: GuestCharge) -> GuestChargeResponse:
    subtotal = (charge.quantity * charge.unit_amount).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    total = subtotal + charge.tax_amount
    return GuestChargeResponse(
        id=charge.id,
        booking_id=charge.booking_id,
        guest_id=charge.guest_id,
        charge_code=charge.charge_code,
        description=charge.description,
        quantity=charge.quantity,
        unit_amount=charge.unit_amount,
        tax_amount=charge.tax_amount,
        total_amount=total,
        currency=charge.currency,
        occurred_at=charge.occurred_at,
    )


@router.get("/arrivals", response_model=ArrivalListResponse)
async def list_arrivals(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_any_permission("frontdesk.read", "frontdesk.manage"))],
    arrival_date: date | None = None,
) -> ArrivalListResponse:
    try:
        selected_date, items = await _service(database).arrivals(property_id, arrival_date)
    except (FrontDeskNotFound, FrontDeskConflict) as exc:
        _raise_front_desk_error(exc)
    return ArrivalListResponse(
        property_id=property_id,
        arrival_date=selected_date,
        items=[FrontDeskArrival.model_validate(item) for item in items],
    )


@router.get("/capabilities", response_model=FrontDeskCapabilitiesResponse)
async def list_front_desk_capabilities(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
) -> FrontDeskCapabilitiesResponse:
    return FrontDeskCapabilitiesResponse(permissions=await _service(database).capabilities())


@router.get("/rooms", response_model=list[OperationalRoomOption])
async def list_operational_rooms(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[
        None,
        Depends(
            require_any_permission(
                "frontdesk.read",
                "frontdesk.manage",
                "housekeeping.read",
                "housekeeping.manage",
                "maintenance.read",
                "maintenance.manage",
            )
        ),
    ],
) -> list[OperationalRoomOption]:
    try:
        rooms = await _service(database).list_rooms(property_id)
    except FrontDeskNotFound as exc:
        _raise_front_desk_error(exc)
    return [OperationalRoomOption.model_validate(room) for room in rooms]


@router.get(
    "/bookings/{booking_id}/rooms",
    response_model=list[RoomAssignmentOption],
)
async def list_room_assignment_options(
    booking_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_any_permission("frontdesk.read", "frontdesk.manage"))],
) -> list[RoomAssignmentOption]:
    try:
        options = await _service(database).available_rooms(booking_id)
    except (FrontDeskNotFound, FrontDeskConflict) as exc:
        _raise_front_desk_error(exc)
    return [RoomAssignmentOption.model_validate(option) for option in options]


@router.put(
    "/bookings/{booking_id}/room",
    response_model=FrontDeskOperationResponse,
)
async def assign_booking_room(
    booking_id: UUID,
    payload: RoomAssignmentRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("frontdesk.manage"))],
) -> FrontDeskOperationResponse:
    _require_mutation(request)
    try:
        result = await _service(database).assign_room(booking_id, payload.room_id)
    except (FrontDeskNotFound, FrontDeskConflict, FrontDeskRoomNotReady) as exc:
        _raise_front_desk_error(exc)
    return FrontDeskOperationResponse.model_validate(result)


@router.post(
    "/bookings/{booking_id}/check-in",
    response_model=FrontDeskOperationResponse,
)
async def check_in_guest(
    booking_id: UUID,
    payload: CheckInRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("frontdesk.manage"))],
) -> FrontDeskOperationResponse:
    _require_mutation(request)
    try:
        result = await _service(database).check_in(booking_id, payload.notes)
    except (
        FrontDeskNotFound,
        FrontDeskConflict,
        FrontDeskRoomNotReady,
    ) as exc:
        _raise_front_desk_error(exc)
    return FrontDeskOperationResponse.model_validate(result)


@router.post(
    "/bookings/{booking_id}/check-out",
    response_model=FrontDeskOperationResponse,
)
async def check_out_guest(
    booking_id: UUID,
    payload: CheckOutRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("frontdesk.manage"))],
) -> FrontDeskOperationResponse:
    _require_mutation(request)
    try:
        result = await _service(database).check_out(booking_id, payload.notes)
    except (FrontDeskNotFound, FrontDeskConflict) as exc:
        _raise_front_desk_error(exc)
    return FrontDeskOperationResponse.model_validate(result)


@router.get(
    "/bookings/{booking_id}/charges",
    response_model=ChargeListResponse,
)
async def list_booking_charges(
    booking_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_any_permission("frontdesk.read", "frontdesk.manage"))],
) -> ChargeListResponse:
    try:
        charges = await _service(database).list_charges(booking_id)
    except FrontDeskNotFound as exc:
        _raise_front_desk_error(exc)
    return ChargeListResponse(items=[_charge_response(charge) for charge in charges])


@router.post(
    "/bookings/{booking_id}/charges",
    response_model=GuestChargeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_guest_charge(
    booking_id: UUID,
    payload: GuestChargeCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("frontdesk.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> GuestChargeResponse:
    _require_mutation(request)
    try:
        charge = await _service(database).add_charge(
            booking_id=booking_id,
            charge_code=payload.charge_code,
            description=payload.description,
            quantity=payload.quantity,
            unit_amount=payload.unit_amount,
            idempotency_key=idempotency_key,
        )
    except (FrontDeskNotFound, FrontDeskConflict, FrontDeskIdempotencyConflict) as exc:
        _raise_front_desk_error(exc)
    return _charge_response(charge)


@router.get("/staff/housekeeping", response_model=list[StaffOption])
async def list_housekeeping_staff(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("housekeeping.manage"))],
) -> list[StaffOption]:
    return [
        StaffOption.model_validate(item)
        for item in await _service(database).list_assignees("housekeeping.task.update")
    ]


@router.get("/staff/maintenance", response_model=list[StaffOption])
async def list_maintenance_staff(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("maintenance.manage"))],
) -> list[StaffOption]:
    return [
        StaffOption.model_validate(item)
        for item in await _service(database).list_assignees("maintenance.task.update")
    ]


@router.get("/staff/tasks", response_model=list[StaffTaskResponse])
async def list_assigned_staff_tasks(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[
        None,
        Depends(
            require_any_permission(
                "housekeeping.task.update",
                "maintenance.task.update",
            )
        ),
    ],
) -> list[StaffTaskResponse]:
    return [
        StaffTaskResponse.model_validate(task)
        for task in await _service(database).list_assigned_tasks()
    ]


@router.patch(
    "/staff/housekeeping/tasks/{task_id}/status",
    response_model=HousekeepingTaskResponse,
)
async def update_assigned_housekeeping_task_status(
    task_id: UUID,
    payload: StaffHousekeepingStatusRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("housekeeping.task.update"))],
) -> HousekeepingTaskResponse:
    _require_mutation(request)
    try:
        task = await _service(database).transition_housekeeping(
            task_id,
            payload.status,
            payload.comment,
            assigned_user_id=database.context.user_id,
        )
    except (FrontDeskNotFound, FrontDeskConflict) as exc:
        _raise_front_desk_error(exc)
    return HousekeepingTaskResponse.model_validate(task)


@router.patch(
    "/staff/maintenance/work-orders/{order_id}/status",
    response_model=MaintenanceWorkOrderResponse,
)
async def update_assigned_maintenance_status(
    order_id: UUID,
    payload: StaffMaintenanceStatusRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("maintenance.task.update"))],
) -> MaintenanceWorkOrderResponse:
    _require_mutation(request)
    try:
        order = await _service(database).transition_maintenance(
            order_id,
            payload.status,
            payload.comment,
            assigned_user_id=database.context.user_id,
        )
    except (FrontDeskNotFound, FrontDeskConflict) as exc:
        _raise_front_desk_error(exc)
    return MaintenanceWorkOrderResponse.model_validate(order)


@router.get("/housekeeping/tasks", response_model=list[HousekeepingTaskResponse])
async def list_housekeeping_tasks(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[
        None,
        Depends(require_any_permission("housekeeping.read", "housekeeping.manage")),
    ],
    task_status: str | None = Query(default=None, alias="status", max_length=30),
) -> list[HousekeepingTaskResponse]:
    try:
        tasks = await _service(database).list_housekeeping(property_id, task_status)
    except FrontDeskNotFound as exc:
        _raise_front_desk_error(exc)
    return [HousekeepingTaskResponse.model_validate(task) for task in tasks]


@router.post(
    "/housekeeping/tasks",
    response_model=HousekeepingTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_housekeeping_task(
    payload: HousekeepingTaskCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("housekeeping.manage"))],
) -> HousekeepingTaskResponse:
    _require_mutation(request)
    try:
        task = await _service(database).create_housekeeping_task(
            property_id=payload.property_id,
            room_id=payload.room_id,
            priority=payload.priority,
            instructions=payload.instructions,
        )
    except (FrontDeskNotFound, FrontDeskConflict) as exc:
        _raise_front_desk_error(exc)
    return HousekeepingTaskResponse.model_validate(task)


@router.patch(
    "/housekeeping/tasks/{task_id}/assignment",
    response_model=HousekeepingTaskResponse,
)
async def assign_housekeeping_task(
    task_id: UUID,
    payload: AssignStaffRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("housekeeping.manage"))],
) -> HousekeepingTaskResponse:
    _require_mutation(request)
    try:
        task = await _service(database).assign_housekeeping(task_id, payload.user_id)
    except (FrontDeskNotFound, FrontDeskConflict, FrontDeskAssigneeNotAllowed) as exc:
        _raise_front_desk_error(exc)
    return HousekeepingTaskResponse.model_validate(task)


@router.patch(
    "/housekeeping/tasks/{task_id}/status",
    response_model=HousekeepingTaskResponse,
)
async def update_housekeeping_task_status(
    task_id: UUID,
    payload: HousekeepingStatusRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("housekeeping.manage"))],
) -> HousekeepingTaskResponse:
    _require_mutation(request)
    try:
        task = await _service(database).transition_housekeeping(
            task_id, payload.status, payload.reason
        )
    except (FrontDeskNotFound, FrontDeskConflict) as exc:
        _raise_front_desk_error(exc)
    return HousekeepingTaskResponse.model_validate(task)


@router.get("/maintenance", response_model=list[MaintenanceWorkOrderResponse])
async def list_maintenance_work_orders(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[
        None,
        Depends(require_any_permission("maintenance.read", "maintenance.manage")),
    ],
    work_order_status: str | None = Query(default=None, alias="status", max_length=30),
) -> list[MaintenanceWorkOrderResponse]:
    try:
        orders = await _service(database).list_maintenance(property_id, work_order_status)
    except FrontDeskNotFound as exc:
        _raise_front_desk_error(exc)
    return [MaintenanceWorkOrderResponse.model_validate(order) for order in orders]


@router.post(
    "/maintenance",
    response_model=MaintenanceWorkOrderResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_maintenance_work_order(
    payload: MaintenanceCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("maintenance.manage"))],
) -> MaintenanceWorkOrderResponse:
    _require_mutation(request)
    try:
        order = await _service(database).create_maintenance_work_order(
            property_id=payload.property_id,
            room_id=payload.room_id,
            title=payload.title,
            description=payload.description,
            priority=payload.priority,
        )
    except (FrontDeskNotFound, FrontDeskConflict) as exc:
        _raise_front_desk_error(exc)
    return MaintenanceWorkOrderResponse.model_validate(order)


@router.patch(
    "/maintenance/{order_id}/assignment",
    response_model=MaintenanceWorkOrderResponse,
)
async def assign_maintenance_work_order(
    order_id: UUID,
    payload: AssignStaffRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("maintenance.manage"))],
) -> MaintenanceWorkOrderResponse:
    _require_mutation(request)
    try:
        order = await _service(database).assign_maintenance(order_id, payload.user_id)
    except (FrontDeskNotFound, FrontDeskConflict, FrontDeskAssigneeNotAllowed) as exc:
        _raise_front_desk_error(exc)
    return MaintenanceWorkOrderResponse.model_validate(order)


@router.patch(
    "/maintenance/{order_id}/status",
    response_model=MaintenanceWorkOrderResponse,
)
async def update_maintenance_work_order_status(
    order_id: UUID,
    payload: MaintenanceStatusRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("maintenance.manage"))],
) -> MaintenanceWorkOrderResponse:
    _require_mutation(request)
    try:
        order = await _service(database).transition_maintenance(
            order_id, payload.status, payload.reason
        )
    except (FrontDeskNotFound, FrontDeskConflict) as exc:
        _raise_front_desk_error(exc)
    return MaintenanceWorkOrderResponse.model_validate(order)
