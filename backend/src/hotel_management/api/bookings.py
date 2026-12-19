from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.auth import _settings, _validate_origin
from hotel_management.api.booking_schemas import (
    AdminBookingRequest,
    AvailabilityRequest,
    AvailabilityResponse,
    BookingFinancialEventResponse,
    BookingHistoryResponse,
    BookingListResponse,
    BookingRequest,
    BookingResponse,
    BookingStatusHistoryResponse,
    BookingTransitionRequest,
    GuestInput,
    OfflinePaymentRequest,
    PaymentResponse,
    PromotionCreate,
    PromotionResponse,
    PromotionUpdate,
    PublicBookingCreated,
    PublicBookingProperty,
    PublicConfirmationRequest,
    RateOption,
    TaxRateUpdate,
)
from hotel_management.api.company_admin import _require_mutation
from hotel_management.api.dependencies import (
    get_db_session,
    get_tenant_database,
    require_permission,
)
from hotel_management.db.models import BookingPromotion, Payment
from hotel_management.db.tenant import TenantContext, TenantDatabase
from hotel_management.db.website_builder_repositories import PublicWebsiteRepository
from hotel_management.services.booking_engine import (
    BookingEngine,
    BookingIdempotencyConflict,
    BookingNotFound,
    BookingUnavailable,
    InvalidBookingRate,
    InvalidBookingTransition,
    InvalidPromotion,
    PaymentAmountInvalid,
)
from hotel_management.services.notifications import (
    enqueue_booking_notification,
    enqueue_payment_receipt,
)

company_router = APIRouter(
    prefix="/api/v1/company-admin/bookings",
    tags=["bookings"],
)
public_router = APIRouter(
    prefix="/api/v1/public/bookings",
    tags=["public bookings"],
)


@asynccontextmanager
async def _public_database(
    session: AsyncSession, tenant_slug: str
) -> AsyncGenerator[TenantDatabase, None]:
    async with session.begin():
        tenant = await PublicWebsiteRepository(session).resolve_tenant(tenant_slug)
        if tenant is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Booking website not found.",
            )
        await session.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(tenant.id)},
        )
        yield TenantDatabase(
            session=session,
            context=TenantContext(
                user_id=UUID(int=0),
                tenant_id=tenant.id,
                company_id=None,
            ),
        )


def _engine(database: TenantDatabase, request: Request | None = None) -> BookingEngine:
    settings = _settings(request) if request is not None else None
    return BookingEngine(
        database,
        confirmation_secret=settings.access_token_secret if settings else None,
    )


def _booking_conflict(error: IntegrityError) -> None:
    original = error.orig
    diagnostic = getattr(original, "diag", None)
    constraint = getattr(diagnostic, "constraint_name", None) or getattr(
        original, "constraint_name", None
    )
    if constraint == "uq_payments_provider_reference":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "A payment with this reference already exists. "
                "Enter a unique receipt/reference or leave it blank."
            ),
        ) from error
    if constraint in {
        "ex_room_allocations_no_overlap",
        "uq_booking_promotions_code",
        "uq_booking_idempotency_key",
        "uq_payments_idempotency",
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The booking conflicts with another request or unique record.",
        ) from error
    raise error


def _raise_engine_error(error: Exception) -> None:
    if isinstance(error, BookingNotFound):
        raise HTTPException(status_code=404, detail="Booking or property not found.") from error
    if isinstance(error, (BookingUnavailable, BookingIdempotencyConflict)):
        raise HTTPException(
            status_code=409,
            detail=(
                "The selected room is no longer available."
                if isinstance(error, BookingUnavailable)
                else "This idempotency key was already used with different request data."
            ),
        ) from error
    if isinstance(error, (InvalidBookingRate, InvalidPromotion)):
        detail = (
            "The selected rate is unavailable for these dates."
            if isinstance(error, InvalidBookingRate)
            else "The promotion code is not valid for this property."
        )
        raise HTTPException(status_code=422, detail=detail) from error
    if isinstance(error, InvalidBookingTransition):
        raise HTTPException(
            status_code=409,
            detail="The booking cannot transition to the requested status.",
        ) from error
    if isinstance(error, PaymentAmountInvalid):
        raise HTTPException(
            status_code=422,
            detail=(
                "Payment amount exceeds the outstanding booking balance of "
                f"{error.outstanding_balance} {error.currency}."
            ),
        ) from error
    raise error


def _booking_response(data: dict[str, object]) -> BookingResponse:
    return BookingResponse.model_validate(data)


def _promotion_response(promotion: BookingPromotion) -> PromotionResponse:
    return PromotionResponse(
        id=promotion.id,
        property_id=promotion.property_id,
        code=promotion.code,
        discount_type=promotion.discount_type,
        discount_value=promotion.discount_value,
        status=promotion.status,
    )


def _payment_response(payment: Payment) -> PaymentResponse:
    return PaymentResponse(
        id=payment.id,
        booking_id=payment.booking_id,
        amount=payment.amount,
        currency=payment.currency,
        provider=payment.provider,
        provider_reference=payment.provider_reference,
        status=payment.status,
        paid_at=payment.paid_at,
    )


@public_router.get("/{tenant_slug}/properties", response_model=list[PublicBookingProperty])
async def public_booking_properties(
    tenant_slug: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[PublicBookingProperty]:
    async with _public_database(session, tenant_slug) as database:
        engine = _engine(database)
        properties = await engine.list_public_properties()
        options = []
        for property_record in properties:
            options.extend(await engine.public_booking_options(property_record["property_id"]))
        return [PublicBookingProperty.model_validate(item) for item in options]


@public_router.post(
    "/{tenant_slug}/availability",
    response_model=AvailabilityResponse,
)
async def public_availability(
    tenant_slug: str,
    payload: AvailabilityRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AvailabilityResponse:
    async with _public_database(session, tenant_slug) as database:
        engine = _engine(database)
        try:
            options = await engine.availability_options(
                payload.property_id,
                payload.check_in,
                payload.check_out,
                payload.adults,
                payload.children,
                payload.room_type_id,
                payload.promotion_code,
            )
        except (BookingNotFound, InvalidPromotion) as exc:
            if isinstance(exc, BookingNotFound):
                raise HTTPException(status_code=404, detail="Property not found.") from exc
            _raise_engine_error(exc)
        return AvailabilityResponse(
            property_id=payload.property_id,
            check_in=payload.check_in,
            check_out=payload.check_out,
            options=[RateOption.model_validate(item) for item in options],
        )


@public_router.post(
    "/{tenant_slug}/holds",
    response_model=PublicBookingCreated,
    status_code=status.HTTP_201_CREATED,
)
async def create_public_booking(
    tenant_slug: str,
    payload: BookingRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> PublicBookingCreated:
    settings = _settings(request)
    _validate_origin(request, settings)
    if settings.access_token_secret is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Public booking confirmation is not configured.",
        )
    async with _public_database(session, tenant_slug) as database:
        engine = _engine(database, request)
        try:
            booking, token = await engine.create_booking(
                payload,
                source="public",
                public=True,
                idempotency_key=idempotency_key,
            )
            _, response_data = await engine.get_booking(booking.id)
        except (
            BookingNotFound,
            BookingUnavailable,
            BookingIdempotencyConflict,
            InvalidBookingRate,
            InvalidPromotion,
        ) as exc:
            _raise_engine_error(exc)
        except IntegrityError as exc:
            _booking_conflict(exc)
        if token is None:
            raise HTTPException(status_code=500, detail="Booking confirmation token missing.")
        return PublicBookingCreated(
            booking=_booking_response(response_data),
            confirmation_token=token,
        )


@public_router.post(
    "/{tenant_slug}/{booking_id}/confirm",
    response_model=BookingResponse,
)
async def confirm_public_booking(
    tenant_slug: str,
    booking_id: UUID,
    payload: PublicConfirmationRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> BookingResponse:
    _validate_origin(request, _settings(request))
    async with _public_database(session, tenant_slug) as database:
        engine = _engine(database)
        try:
            booking = await engine.confirm_public_booking(booking_id, payload.confirmation_token)
            await enqueue_booking_notification(database, booking, "booking_confirmation")
            _, response_data = await engine.get_booking(booking.id)
        except (BookingNotFound, InvalidBookingTransition) as exc:
            _raise_engine_error(exc)
        return _booking_response(response_data)


@company_router.get("", response_model=BookingListResponse)
async def list_bookings(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.read"))],
    limit: int = Query(default=100, ge=1, le=500),
) -> BookingListResponse:
    try:
        items = await _engine(database).list_bookings(property_id, limit=limit)
    except BookingNotFound as exc:
        _raise_engine_error(exc)
    return BookingListResponse(items=[_booking_response(item) for item in items])


@company_router.post("/availability", response_model=AvailabilityResponse)
async def company_availability(
    payload: AvailabilityRequest,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.read"))],
) -> AvailabilityResponse:
    try:
        options = await _engine(database).availability_options(
            payload.property_id,
            payload.check_in,
            payload.check_out,
            payload.adults,
            payload.children,
            payload.room_type_id,
            payload.promotion_code,
        )
    except (BookingNotFound, InvalidPromotion) as exc:
        if isinstance(exc, BookingNotFound):
            raise HTTPException(status_code=404, detail="Property not found.") from exc
        _raise_engine_error(exc)
    return AvailabilityResponse(
        property_id=payload.property_id,
        check_in=payload.check_in,
        check_out=payload.check_out,
        options=[RateOption.model_validate(item) for item in options],
    )


@company_router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
async def create_admin_booking(
    payload: AdminBookingRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> BookingResponse:
    _require_mutation(request)
    engine = _engine(database, request)
    try:
        booking, _ = await engine.create_booking(
            payload,
            source=payload.source,
            public=False,
            idempotency_key=idempotency_key,
            initial_status=payload.initial_status,
        )
        if booking.status == "confirmed":
            await enqueue_booking_notification(database, booking, "booking_confirmation")
        _, response_data = await engine.get_booking(booking.id)
    except (
        BookingNotFound,
        BookingUnavailable,
        BookingIdempotencyConflict,
        InvalidBookingRate,
        InvalidPromotion,
    ) as exc:
        _raise_engine_error(exc)
    except IntegrityError as exc:
        _booking_conflict(exc)
    return _booking_response(response_data)


@company_router.post("/{booking_id}/status", response_model=BookingResponse)
async def transition_booking(
    booking_id: UUID,
    payload: BookingTransitionRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.manage"))],
) -> BookingResponse:
    _require_mutation(request)
    target_status = payload.status.casefold()
    reason = payload.reason
    try:
        booking = await _engine(database).transition(booking_id, target_status, reason)
        if target_status == "confirmed":
            await enqueue_booking_notification(database, booking, "booking_confirmation")
        elif target_status == "cancelled":
            await enqueue_booking_notification(database, booking, "booking_cancellation")
        _, response_data = await _engine(database).get_booking(booking.id)
    except (BookingNotFound, InvalidBookingTransition) as exc:
        _raise_engine_error(exc)
    except IntegrityError as exc:
        _booking_conflict(exc)
    return _booking_response(response_data)


@company_router.get("/{booking_id}/history", response_model=BookingHistoryResponse)
async def booking_history(
    booking_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.read"))],
) -> BookingHistoryResponse:
    try:
        data, history, payment_history, paid_total, outstanding_balance = (
            await _engine(database).booking_history(booking_id)
        )
    except BookingNotFound as exc:
        _raise_engine_error(exc)
    return BookingHistoryResponse(
        booking=_booking_response(data),
        history=[
            BookingStatusHistoryResponse(
                sequence_no=item.sequence_no,
                from_status=item.from_status,
                to_status=item.to_status.upper(),
                changed_at=item.changed_at,
                actor_user_id=item.actor_user_id,
                reason=item.reason,
            )
            for item in history
        ],
        payment_history=[
            BookingFinancialEventResponse.model_validate(item) for item in payment_history
        ],
        paid_total=paid_total,
        outstanding_balance=outstanding_balance,
    )


@company_router.get("/guests", response_model=list[dict[str, object]])
async def list_guests(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.read"))],
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, object]]:
    try:
        return await _engine(database).list_guests(property_id, limit=limit)
    except BookingNotFound as exc:
        _raise_engine_error(exc)


@company_router.post("/properties/{property_id}/guests", response_model=dict[str, object])
async def create_guest(
    property_id: UUID,
    payload: GuestInput,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.manage"))],
) -> dict[str, object]:
    _require_mutation(request)
    engine = _engine(database)
    if await engine.get_property(property_id) is None:
        raise HTTPException(status_code=404, detail="Property not found.")
    return await engine.create_guest(payload)


@company_router.get("/properties/{property_id}/promotions", response_model=list[PromotionResponse])
async def list_promotions(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.read"))],
    limit: int = Query(default=100, ge=1, le=500),
) -> list[PromotionResponse]:
    try:
        promotions = await _engine(database).list_promotions(property_id, limit=limit)
    except BookingNotFound as exc:
        _raise_engine_error(exc)
    return [_promotion_response(item) for item in promotions]


@company_router.post(
    "/properties/{property_id}/promotions",
    response_model=PromotionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_promotion(
    property_id: UUID,
    payload: PromotionCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.manage"))],
) -> PromotionResponse:
    _require_mutation(request)
    if payload.property_id != property_id:
        raise HTTPException(status_code=422, detail="Promotion property does not match the route.")
    try:
        promotion = await _engine(database).create_promotion(payload.model_dump())
    except IntegrityError as exc:
        _booking_conflict(exc)
    if promotion is None:
        raise HTTPException(status_code=404, detail="Property not found.")
    return _promotion_response(promotion)


@company_router.patch(
    "/properties/{property_id}/promotions/{promotion_id}",
    response_model=PromotionResponse,
)
async def update_promotion(
    property_id: UUID,
    promotion_id: UUID,
    payload: PromotionUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.manage"))],
) -> PromotionResponse:
    _require_mutation(request)
    promotion = await _engine(database).update_promotion(property_id, promotion_id, payload.status)
    if promotion is None:
        raise HTTPException(status_code=404, detail="Promotion not found.")
    return _promotion_response(promotion)


@company_router.put("/properties/{property_id}/tax-rate")
async def update_tax_rate(
    property_id: UUID,
    payload: TaxRateUpdate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("properties.manage"))],
) -> dict[str, object]:
    _require_mutation(request)
    property_record = await _engine(database).set_tax_rate(property_id, payload.tax_rate)
    if property_record is None:
        raise HTTPException(status_code=404, detail="Property not found.")
    return {"tax_rate": property_record.tax_rate}


@company_router.post("/{booking_id}/offline-payments", response_model=PaymentResponse)
async def record_offline_payment(
    booking_id: UUID,
    payload: OfflinePaymentRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("bookings.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> PaymentResponse:
    _require_mutation(request)
    try:
        payment = await _engine(database).register_offline_payment(
            booking_id,
            payload.amount,
            payload.reference,
            idempotency_key,
        )
        await enqueue_payment_receipt(database, payment)
    except (BookingNotFound, BookingIdempotencyConflict, PaymentAmountInvalid) as exc:
        _raise_engine_error(exc)
    except IntegrityError as exc:
        _booking_conflict(exc)
    return _payment_response(payment)
