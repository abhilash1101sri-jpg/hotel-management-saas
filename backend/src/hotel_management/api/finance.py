import hashlib
import hmac
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.api.company_admin import _require_mutation
from hotel_management.api.dependencies import (
    get_db_session,
    get_tenant_database,
    require_permission,
)
from hotel_management.api.finance_schemas import (
    DiscountCreate,
    ExpenseCategoryCreate,
    ExpenseCategoryResponse,
    ExpenseCreate,
    ExpenseResponse,
    FinanceBookingOption,
    FinanceCapabilitiesResponse,
    FinanceGuestOption,
    FinanceReportResponse,
    FinanceReportRow,
    GuestChargeCreate,
    GuestChargeResponse,
    GuestLedgerResponse,
    InvoiceCreate,
    InvoiceDetailResponse,
    InvoiceItemResponse,
    InvoiceResponse,
    LedgerAdjustmentCreate,
    LedgerEntryResponse,
    OnlineCheckoutCreate,
    OnlineCheckoutResponse,
    PaymentCreate,
    PaymentResponse,
    PaymentWebhookPayload,
    ReasonRequest,
    RefundCreate,
    RefundResponse,
)
from hotel_management.core.config import Settings, get_settings
from hotel_management.db.models import Payment
from hotel_management.db.tenant import TenantDatabase
from hotel_management.services.finance import (
    FinanceConflict,
    FinanceIdempotencyConflict,
    FinanceNotFound,
    FinanceService,
    process_payment_webhook,
)
from hotel_management.services.notifications import (
    enqueue_payment_receipt,
    enqueue_refund_confirmation,
)

router = APIRouter(prefix="/api/v1/company-admin/finance", tags=["financial management"])
webhook_router = APIRouter(prefix="/api/v1/payment-webhooks", tags=["payment webhooks"])


def _service(database: TenantDatabase) -> FinanceService:
    return FinanceService(database)


def _raise_finance_error(error: Exception) -> None:
    if isinstance(error, FinanceNotFound):
        raise HTTPException(status_code=404, detail="Financial record not found.") from error
    if isinstance(error, FinanceConflict):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, FinanceIdempotencyConflict):
        raise HTTPException(
            status_code=409,
            detail="This idempotency key was already used with different financial data.",
        ) from error
    if isinstance(error, ValueError):
        raise HTTPException(status_code=422, detail=str(error)) from error
    raise error


def _charge_response(charge) -> GuestChargeResponse:
    subtotal = (charge.quantity * charge.unit_amount).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return GuestChargeResponse(
        id=charge.id,
        property_id=charge.property_id,
        guest_id=charge.guest_id,
        booking_id=charge.booking_id,
        charge_code=charge.charge_code,
        description=charge.description,
        quantity=charge.quantity,
        unit_amount=charge.unit_amount,
        tax_amount=charge.tax_amount,
        total_amount=subtotal + charge.tax_amount,
        tax_rate_snapshot=charge.tax_rate_snapshot,
        currency=charge.currency,
        occurred_at=charge.occurred_at,
    )


@router.get("/capabilities", response_model=FinanceCapabilitiesResponse)
async def finance_capabilities(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
) -> FinanceCapabilitiesResponse:
    return FinanceCapabilitiesResponse(permissions=await _service(database).capabilities())


@router.get("/guests/{guest_id}/ledger", response_model=GuestLedgerResponse)
async def guest_ledger(
    guest_id: UUID,
    currency: Annotated[str, Query(min_length=3, max_length=3)],
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
    property_id: UUID | None = None,
    booking_id: UUID | None = None,
) -> GuestLedgerResponse:
    rows, debit, credit = await _service(database).ledger(
        guest_id, currency.upper(), property_id, booking_id
    )
    return GuestLedgerResponse(
        guest_id=guest_id,
        currency=currency.upper(),
        debit_total=debit,
        credit_total=credit,
        balance=debit - credit,
        items=[LedgerEntryResponse.model_validate(row) for row in rows],
    )


@router.get("/guests", response_model=list[FinanceGuestOption])
async def list_finance_guests(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
) -> list[FinanceGuestOption]:
    try:
        guests = await _service(database).guests(property_id)
    except FinanceNotFound as exc:
        _raise_finance_error(exc)
    return [FinanceGuestOption.model_validate(guest) for guest in guests]


@router.get("/bookings", response_model=list[FinanceBookingOption])
async def list_finance_bookings(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
) -> list[FinanceBookingOption]:
    bookings = await _service(database).bookings(property_id)
    return [FinanceBookingOption.model_validate(booking) for booking in bookings]


@router.post(
    "/charges",
    response_model=GuestChargeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_guest_charge(
    payload: GuestChargeCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> GuestChargeResponse:
    _require_mutation(request)
    try:
        charge = await _service(database).add_charge(
            property_id=payload.property_id,
            guest_id=payload.guest_id,
            booking_id=payload.booking_id,
            charge_code=payload.charge_code,
            description=payload.description,
            quantity=payload.quantity,
            unit_amount=payload.unit_amount,
            idempotency_key=idempotency_key,
        )
    except (FinanceNotFound, FinanceConflict, FinanceIdempotencyConflict, ValueError) as exc:
        _raise_finance_error(exc)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="The charge conflicts with a prior posting."
        ) from exc
    return _charge_response(charge)


@router.post("/discounts", response_model=list[LedgerEntryResponse], status_code=201)
async def post_discount(
    payload: DiscountCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> list[LedgerEntryResponse]:
    _require_mutation(request)
    try:
        entries = await _service(database).add_discount(
            property_id=payload.property_id,
            guest_id=payload.guest_id,
            booking_id=payload.booking_id,
            amount=payload.amount,
            currency=payload.currency,
            reason=payload.reason,
            idempotency_key=idempotency_key,
        )
    except (FinanceNotFound, FinanceConflict, FinanceIdempotencyConflict, ValueError) as exc:
        _raise_finance_error(exc)
    return [LedgerEntryResponse.model_validate(entry) for entry in entries]


@router.post("/adjustments", response_model=LedgerEntryResponse, status_code=201)
async def post_adjustment(
    payload: LedgerAdjustmentCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> LedgerEntryResponse:
    _require_mutation(request)
    try:
        entry = await _service(database).add_adjustment(
            property_id=payload.property_id,
            guest_id=payload.guest_id,
            booking_id=payload.booking_id,
            amount=payload.amount,
            currency=payload.currency,
            direction=payload.direction,
            reason=payload.reason,
            idempotency_key=idempotency_key,
        )
    except (FinanceNotFound, FinanceConflict, FinanceIdempotencyConflict, ValueError) as exc:
        _raise_finance_error(exc)
    return LedgerEntryResponse.model_validate(entry)


@router.post(
    "/ledger/{entry_id}/reversals",
    response_model=LedgerEntryResponse,
    status_code=201,
)
async def reverse_ledger_entry(
    entry_id: UUID,
    payload: ReasonRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.manage"))],
) -> LedgerEntryResponse:
    _require_mutation(request)
    try:
        entry = await _service(database).reverse_ledger_entry(entry_id, payload.reason)
    except (FinanceNotFound, FinanceConflict, ValueError) as exc:
        _raise_finance_error(exc)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="This ledger entry has already been reversed."
        ) from exc
    return LedgerEntryResponse.model_validate(entry)


@router.post("/payments", response_model=PaymentResponse, status_code=201)
async def record_payment(
    payload: PaymentCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> PaymentResponse:
    _require_mutation(request)
    try:
        payment = await _service(database).add_payment(
            property_id=payload.property_id,
            guest_id=payload.guest_id,
            booking_id=payload.booking_id,
            invoice_id=payload.invoice_id,
            amount=payload.amount,
            currency=payload.currency,
            reference=payload.reference,
            idempotency_key=idempotency_key,
        )
        await enqueue_payment_receipt(database, payment)
    except (FinanceNotFound, FinanceConflict, FinanceIdempotencyConflict, ValueError) as exc:
        _raise_finance_error(exc)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="The payment conflicts with a prior posting."
        ) from exc
    return PaymentResponse.model_validate(payment)


@router.post(
    "/payments/checkout",
    response_model=OnlineCheckoutResponse,
    status_code=201,
)
async def create_online_checkout(
    payload: OnlineCheckoutCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> OnlineCheckoutResponse:
    _require_mutation(request)
    settings = getattr(request.app.state, "settings", None)
    settings = settings if isinstance(settings, Settings) else get_settings()
    if not settings.stripe_secret_key:
        raise HTTPException(status_code=503, detail="Online payments are not configured.")
    if not settings.stripe_success_url or not settings.stripe_cancel_url:
        raise HTTPException(
            status_code=503,
            detail="Online payment return URLs are not configured.",
        )
    try:
        import stripe

        stripe.api_key = settings.stripe_secret_key
        payment, checkout_url, session_id = await _service(database).create_online_checkout(
            property_id=payload.property_id,
            guest_id=payload.guest_id,
            booking_id=payload.booking_id,
            invoice_id=payload.invoice_id,
            amount=payload.amount,
            currency=payload.currency,
            idempotency_key=idempotency_key,
            success_url=settings.stripe_success_url,
            cancel_url=settings.stripe_cancel_url,
        )
    except (FinanceNotFound, FinanceConflict, FinanceIdempotencyConflict, ValueError) as exc:
        _raise_finance_error(exc)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="The payment provider is unavailable.") from exc
    return OnlineCheckoutResponse(
        payment_id=payment.id,
        checkout_url=checkout_url,
        session_id=session_id,
    )


@router.get("/payments", response_model=list[PaymentResponse])
async def list_payments(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
) -> list[PaymentResponse]:
    payments = await _service(database).payments(property_id)
    return [PaymentResponse.model_validate(payment) for payment in payments]


@router.post(
    "/payments/{payment_id}/refunds",
    response_model=RefundResponse,
    status_code=201,
)
async def refund_payment(
    payment_id: UUID,
    payload: RefundCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.refunds.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> RefundResponse:
    _require_mutation(request)
    settings = getattr(request.app.state, "settings", None)
    settings = settings if isinstance(settings, Settings) else get_settings()
    try:
        if settings.stripe_secret_key:
            import stripe

            stripe.api_key = settings.stripe_secret_key
        refund = await _service(database).refund_payment(
            payment_id,
            amount=payload.amount,
            reason=payload.reason,
            idempotency_key=idempotency_key,
        )
        payment = await database.session.scalar(
            select(Payment).where(
                Payment.tenant_id == database.context.tenant_id,
                Payment.id == refund.payment_id,
            )
        )
        if payment is None:
            raise HTTPException(status_code=404, detail="Payment not found.")
        await enqueue_refund_confirmation(database, refund, payment)
    except (FinanceNotFound, FinanceConflict, FinanceIdempotencyConflict, ValueError) as exc:
        _raise_finance_error(exc)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="The refund conflicts with a prior posting."
        ) from exc
    return RefundResponse.model_validate(refund)


@router.post("/invoices", response_model=InvoiceResponse, status_code=201)
async def issue_invoice(
    payload: InvoiceCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.invoices.manage"))],
) -> InvoiceResponse:
    _require_mutation(request)
    try:
        invoice = await _service(database).create_invoice(
            property_id=payload.property_id,
            guest_id=payload.guest_id,
            booking_id=payload.booking_id,
            currency=payload.currency,
            due_at=payload.due_at,
        )
    except (FinanceNotFound, FinanceConflict, ValueError) as exc:
        _raise_finance_error(exc)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="The invoice conflicts with existing records."
        ) from exc
    return InvoiceResponse.model_validate(invoice)


@router.get("/invoices", response_model=list[InvoiceResponse])
async def list_invoices(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
) -> list[InvoiceResponse]:
    invoices = await _service(database).invoices(property_id)
    return [InvoiceResponse.model_validate(invoice) for invoice in invoices]


@router.get("/invoices/{invoice_id}", response_model=InvoiceDetailResponse)
async def get_invoice(
    invoice_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
) -> InvoiceDetailResponse:
    try:
        invoice, items = await _service(database).invoice_detail(invoice_id)
    except FinanceNotFound as exc:
        _raise_finance_error(exc)
    return InvoiceDetailResponse(
        **InvoiceResponse.model_validate(invoice).model_dump(),
        items=[InvoiceItemResponse.model_validate(item) for item in items],
    )


@router.post(
    "/expense-categories",
    response_model=ExpenseCategoryResponse,
    status_code=201,
)
async def create_expense_category(
    payload: ExpenseCategoryCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.expenses.manage"))],
) -> ExpenseCategoryResponse:
    _require_mutation(request)
    try:
        category = await _service(database).create_expense_category(payload.code, payload.name)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="An expense category with that code exists."
        ) from exc
    return ExpenseCategoryResponse.model_validate(category)


@router.get("/expense-categories", response_model=list[ExpenseCategoryResponse])
async def list_expense_categories(
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
) -> list[ExpenseCategoryResponse]:
    categories = await _service(database).expense_categories()
    return [ExpenseCategoryResponse.model_validate(category) for category in categories]


@router.post("/expenses", response_model=ExpenseResponse, status_code=201)
async def create_expense(
    payload: ExpenseCreate,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.expenses.manage"))],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=16, max_length=200)],
) -> ExpenseResponse:
    _require_mutation(request)
    try:
        expense = await _service(database).create_expense(
            property_id=payload.property_id,
            category_id=payload.category_id,
            description=payload.description,
            amount=payload.amount,
            currency=payload.currency,
            expense_date=payload.expense_date,
            vendor_name=payload.vendor_name,
            reference=payload.reference,
            idempotency_key=idempotency_key,
        )
    except (FinanceNotFound, FinanceConflict, FinanceIdempotencyConflict, ValueError) as exc:
        _raise_finance_error(exc)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="The expense conflicts with a prior posting."
        ) from exc
    return ExpenseResponse.model_validate(expense)


@router.get("/expenses", response_model=list[ExpenseResponse])
async def list_expenses(
    property_id: UUID,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
) -> list[ExpenseResponse]:
    expenses = await _service(database).expenses(property_id)
    return [ExpenseResponse.model_validate(expense) for expense in expenses]


@router.post("/expenses/{expense_id}/reversals", response_model=ExpenseResponse, status_code=201)
async def reverse_expense(
    expense_id: UUID,
    payload: ReasonRequest,
    request: Request,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.expenses.manage"))],
) -> ExpenseResponse:
    _require_mutation(request)
    try:
        reversal = await _service(database).reverse_expense(expense_id, payload.reason)
    except (FinanceNotFound, FinanceConflict, ValueError) as exc:
        _raise_finance_error(exc)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="The expense has already been reversed."
        ) from exc
    return ExpenseResponse.model_validate(reversal)


@router.get("/reports/summary", response_model=FinanceReportResponse)
async def financial_report(
    property_id: UUID,
    from_date: date,
    through_date: date,
    database: Annotated[TenantDatabase, Depends(get_tenant_database)],
    _: Annotated[None, Depends(require_permission("finance.read"))],
) -> FinanceReportResponse:
    if through_date < from_date:
        raise HTTPException(status_code=422, detail="through_date must not precede from_date.")
    try:
        rows = await _service(database).report(property_id, from_date, through_date)
    except FinanceNotFound as exc:
        _raise_finance_error(exc)
    return FinanceReportResponse(
        property_id=property_id,
        from_date=from_date,
        through_date=through_date,
        rows=[FinanceReportRow.model_validate(row) for row in rows],
    )


@webhook_router.post("/{provider}")
async def receive_payment_webhook(
    provider: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    signature: Annotated[str | None, Header(alias="X-Payment-Signature")] = None,
    stripe_signature: Annotated[str | None, Header(alias="Stripe-Signature")] = None,
) -> dict[str, bool]:
    raw_body = await request.body()
    if len(raw_body) > 16_384:
        raise HTTPException(status_code=413, detail="Webhook payload is too large.")
    settings = getattr(request.app.state, "settings", None)
    settings = settings if isinstance(settings, Settings) else get_settings()
    if provider.casefold() == "stripe":
        if not settings.stripe_webhook_secret or not stripe_signature:
            raise HTTPException(
                status_code=503,
                detail="Stripe webhook verification is not configured.",
            )
        try:
            import stripe

            event = stripe.Webhook.construct_event(
                raw_body,
                stripe_signature,
                settings.stripe_webhook_secret,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=401,
                detail="Invalid Stripe webhook signature.",
            ) from exc
        event_type = event["type"]
        if event_type not in {
            "checkout.session.completed",
            "checkout.session.async_payment_failed",
        }:
            return {"accepted": True, "duplicate": False}
        checkout = event["data"]["object"]
        metadata = checkout.get("metadata") or {}
        try:
            tenant_id = UUID(str(metadata["tenant_id"]))
        except (KeyError, ValueError, TypeError) as exc:
            raise HTTPException(
                status_code=422,
                detail="Stripe metadata is missing tenant context.",
            ) from exc
        amount_total = checkout.get("amount_total")
        currency = checkout.get("currency")
        session_id = checkout.get("id")
        if amount_total is None or not currency or not session_id:
            raise HTTPException(status_code=422, detail="Invalid Stripe checkout payload.")
        payload_model = PaymentWebhookPayload(
            tenant_id=tenant_id,
            provider="stripe",
            event_id=str(event["id"]),
            event_type=(
                "payment.succeeded"
                if event_type == "checkout.session.completed"
                else "payment.failed"
            ),
            provider_reference=str(session_id),
            amount=Decimal(amount_total).scaleb(-2),
            currency=str(currency),
        )
    else:
        try:
            payload_model = PaymentWebhookPayload.model_validate_json(raw_body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail="Invalid payment webhook payload.") from exc
        secret = settings.payment_webhook_secret
        if not secret:
            raise HTTPException(
                status_code=503, detail="Payment webhook verification is not configured."
            )
        supplied_signature = signature.removeprefix("sha256=").strip() if signature else ""
        expected_signature = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(supplied_signature, expected_signature):
            raise HTTPException(status_code=401, detail="Invalid payment webhook signature.")
        if payload_model.provider != provider:
            raise HTTPException(
                status_code=400,
                detail="Webhook provider does not match the route.",
            )

    try:
        async with session.begin():
            processed = await process_payment_webhook(
                session,
                payload=payload_model.model_dump(),
                payload_sha256=hashlib.sha256(raw_body).hexdigest(),
            )
    except FinanceNotFound as exc:
        raise HTTPException(status_code=404, detail="Payment reference not found.") from exc
    except FinanceConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409, detail="Webhook event conflicts with a prior event."
        ) from exc
    return {"accepted": True, "duplicate": not processed}
