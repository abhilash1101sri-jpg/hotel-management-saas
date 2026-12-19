from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from email.message import EmailMessage
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from azure.core.exceptions import ResourceNotFoundError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker

from hotel_management.core.config import Settings, get_settings
from hotel_management.db.company_reporting_repositories import COMPANY_REPORT_TYPES
from hotel_management.db.models import (
    Booking,
    Guest,
    NotificationOutbox,
    Payment,
    Property,
    Refund,
    ReportJob,
    Tenant,
)
from hotel_management.db.tenant import TenantContext, TenantDatabase
from hotel_management.services.company_reporting import run_company_report
from hotel_management.services.email_delivery import send_email_message
from hotel_management.services.notifications import enqueue_booking_notification
from hotel_management.services.website_media_storage import (
    AzureBlobMediaStorage,
    BlobStorageNotConfigured,
)

logger = logging.getLogger(__name__)
_EXPORT_PAGE_SIZE = 100
_EXPORT_MAX_ROWS = 50_000
_MAX_DELIVERY_ATTEMPTS = 5


async def process_background_tasks(
    *,
    session_factory: async_sessionmaker,
    settings: Settings | None = None,
) -> tuple[int, int]:
    app_settings = settings or get_settings()
    async with session_factory() as session:
        async with session.begin():
            tenants = list(
                await session.scalars(
                    select(Tenant.id).where(Tenant.status == "active").order_by(Tenant.id)
                )
            )

    report_count = 0
    notification_count = 0
    for tenant_id in tenants:
        await _expire_report_exports(session_factory, app_settings, tenant_id)
        report_ids, notification_ids = await _claim_tenant_tasks(session_factory, tenant_id)
        for job_id in report_ids:
            await _generate_report_export(
                session_factory, app_settings, tenant_id=tenant_id, job_id=job_id
            )
            report_count += 1
        for notification_id in notification_ids:
            await _deliver_notification(
                session_factory,
                app_settings,
                tenant_id=tenant_id,
                notification_id=notification_id,
            )
            notification_count += 1
    return report_count, notification_count


async def _expire_report_exports(
    session_factory: async_sessionmaker, settings: Settings, tenant_id: UUID
) -> None:
    async with session_factory() as session:
        async with session.begin():
            await _set_tenant(session, tenant_id)
            expired_jobs = list(
                await session.scalars(
                    select(ReportJob)
                    .where(
                        ReportJob.tenant_id == tenant_id,
                        ReportJob.status == "completed",
                        ReportJob.expires_at <= datetime.now(UTC),
                        ReportJob.blob_key.is_not(None),
                    )
                    .with_for_update(skip_locked=True)
                )
            )
            blob_keys = [(job.id, job.blob_key) for job in expired_jobs]
    storage = AzureBlobMediaStorage(settings, container=settings.azure_report_container)
    for job_id, blob_key in blob_keys:
        try:
            await storage.delete(blob_key)
        except ResourceNotFoundError:
            pass
        except BlobStorageNotConfigured:
            logger.exception("Report storage is not configured while expiring %s.", job_id)
            continue
        except Exception:
            logger.exception("Could not remove expired report export %s.", job_id)
            continue
        async with session_factory() as session:
            async with session.begin():
                await _set_tenant(session, tenant_id)
                job = await session.scalar(
                    select(ReportJob).where(
                        ReportJob.tenant_id == tenant_id,
                        ReportJob.id == job_id,
                    )
                )
                if job is not None and job.status == "completed":
                    job.status = "expired"
                    job.blob_key = None


async def _claim_tenant_tasks(
    session_factory: async_sessionmaker, tenant_id: UUID
) -> tuple[list[UUID], list[UUID]]:
    async with session_factory() as session:
        async with session.begin():
            await _set_tenant(session, tenant_id)
            database = _system_database(session, tenant_id)
            await _enqueue_arrival_reminders(database)
            stale_before = datetime.now(UTC) - timedelta(minutes=15)
            report_jobs = list(
                await session.scalars(
                    select(ReportJob)
                    .where(
                        ReportJob.tenant_id == tenant_id,
                        (
                            (ReportJob.status == "queued")
                            | (
                                (ReportJob.status == "processing")
                                & (ReportJob.locked_at < stale_before)
                            )
                        ),
                    )
                    .order_by(ReportJob.created_at, ReportJob.id)
                    .limit(10)
                    .with_for_update(skip_locked=True)
                )
            )
            for job in report_jobs:
                job.status = "processing"
                job.locked_at = datetime.now(UTC)

            notification_rows = list(
                await session.scalars(
                    select(NotificationOutbox)
                    .where(
                        NotificationOutbox.tenant_id == tenant_id,
                        (
                            (
                                (NotificationOutbox.status == "queued")
                                & (NotificationOutbox.attempts < _MAX_DELIVERY_ATTEMPTS)
                                & (NotificationOutbox.available_at <= datetime.now(UTC))
                            )
                            | (
                                (NotificationOutbox.status == "processing")
                                & (NotificationOutbox.locked_at < stale_before)
                            )
                        ),
                    )
                    .order_by(NotificationOutbox.available_at, NotificationOutbox.id)
                    .limit(25)
                    .with_for_update(skip_locked=True)
                )
            )
            for notification in notification_rows:
                if notification.attempts >= _MAX_DELIVERY_ATTEMPTS:
                    notification.status = "failed"
                    notification.locked_at = None
                    notification.last_error = (
                        "Delivery status was not confirmed after the final attempt."
                    )
                    continue
                notification.status = "processing"
                notification.locked_at = datetime.now(UTC)
                notification.attempts += 1
            return (
                [job.id for job in report_jobs],
                [notification.id for notification in notification_rows],
            )


async def _enqueue_arrival_reminders(database: TenantDatabase) -> None:
    properties = list(
        await database.session.scalars(
            select(Property).where(
                Property.tenant_id == database.context.tenant_id,
                Property.status == "active",
            )
        )
    )
    for property_record in properties:
        arrival_date = datetime.now(ZoneInfo(property_record.timezone)).date() + timedelta(days=1)
        bookings = await database.session.scalars(
            select(Booking)
            .where(
                Booking.tenant_id == database.context.tenant_id,
                Booking.property_id == property_record.id,
                Booking.check_in == arrival_date,
                Booking.status == "confirmed",
            )
            .order_by(Booking.id)
        )
        for booking in bookings:
            await enqueue_booking_notification(database, booking, "arrival_reminder")


async def _generate_report_export(
    session_factory: async_sessionmaker,
    settings: Settings,
    *,
    tenant_id: UUID,
    job_id: UUID,
) -> None:
    try:
        async with session_factory() as session:
            async with session.begin():
                await _set_tenant(session, tenant_id)
                job = await session.scalar(
                    select(ReportJob)
                    .where(ReportJob.tenant_id == tenant_id, ReportJob.id == job_id)
                    .with_for_update()
                )
                if job is None or job.status != "processing":
                    return
                if job.report_type not in COMPANY_REPORT_TYPES:
                    raise ValueError("Unsupported report type in queued export.")
                params = job.parameters
                property_id = UUID(params["property_id"]) if params.get("property_id") else None
                from_date = date.fromisoformat(params["from_date"])
                through_date = date.fromisoformat(params["through_date"])
                database = _system_database(session, tenant_id)
                first_page = await run_company_report(
                    session,
                    database.context,
                    report_type=job.report_type,
                    property_id=property_id,
                    from_date=from_date,
                    through_date=through_date,
                    limit=_EXPORT_PAGE_SIZE,
                    offset=0,
                )
                if first_page.total > _EXPORT_MAX_ROWS:
                    raise ValueError("Export exceeds the 50,000-row limit.")
                rows = list(first_page.items)
                for offset in range(_EXPORT_PAGE_SIZE, first_page.total, _EXPORT_PAGE_SIZE):
                    page = await run_company_report(
                        session,
                        database.context,
                        report_type=job.report_type,
                        property_id=property_id,
                        from_date=from_date,
                        through_date=through_date,
                        limit=_EXPORT_PAGE_SIZE,
                        offset=offset,
                    )
                    rows.extend(page.items)
                blob_key = f"reports/{tenant_id}/{job.id}.csv"
                await AzureBlobMediaStorage(
                    settings, container=settings.azure_report_container
                ).upload(blob_key, _csv_content(rows), "text/csv")
                now = datetime.now(UTC)
                job.status = "completed"
                job.blob_key = blob_key
                job.error_message = None
                job.completed_at = now
                job.expires_at = now + timedelta(hours=24)
                job.locked_at = None
    except Exception:
        logger.exception("Report export %s failed for tenant %s.", job_id, tenant_id)
        async with session_factory() as session:
            async with session.begin():
                await _set_tenant(session, tenant_id)
                job = await session.scalar(
                    select(ReportJob).where(
                        ReportJob.tenant_id == tenant_id,
                        ReportJob.id == job_id,
                    )
                )
                if job is not None and job.status == "processing":
                    job.status = "failed"
                    job.error_message = (
                        "The export could not be generated. Try a smaller date range."
                    )
                    job.locked_at = None


def _csv_content(rows: list[dict[str, Any]]) -> bytes:
    output = io.StringIO(newline="")
    columns = list(rows[0]) if rows else ["no_records"]
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _csv_value(row.get(key)) for key in columns})
    return output.getvalue().encode("utf-8-sig")


def _csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (Decimal, int, float)):
        return str(value)
    if isinstance(value, (dict, list)):
        text_value = json.dumps(value, sort_keys=True, default=str)
    else:
        text_value = str(value)
    if text_value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text_value
    return text_value


async def _deliver_notification(
    session_factory: async_sessionmaker,
    settings: Settings,
    *,
    tenant_id: UUID,
    notification_id: UUID,
) -> None:
    try:
        async with session_factory() as session:
            async with session.begin():
                await _set_tenant(session, tenant_id)
                notification = await session.scalar(
                    select(NotificationOutbox).where(
                        NotificationOutbox.tenant_id == tenant_id,
                        NotificationOutbox.id == notification_id,
                    )
                )
                if notification is None or notification.status != "processing":
                    return
                email = await _notification_email(session, notification)
                email["From"] = settings.smtp_from_email or ""
        await asyncio.to_thread(send_email_message, email, settings)
        async with session_factory() as session:
            async with session.begin():
                await _set_tenant(session, tenant_id)
                notification = await session.scalar(
                    select(NotificationOutbox).where(
                        NotificationOutbox.tenant_id == tenant_id,
                        NotificationOutbox.id == notification_id,
                    )
                )
                if notification is not None:
                    notification.status = "sent"
                    notification.sent_at = datetime.now(UTC)
                    notification.locked_at = None
                    notification.last_error = None
    except Exception as exc:
        logger.exception("Notification %s failed for tenant %s.", notification_id, tenant_id)
        async with session_factory() as session:
            async with session.begin():
                await _set_tenant(session, tenant_id)
                notification = await session.scalar(
                    select(NotificationOutbox).where(
                        NotificationOutbox.tenant_id == tenant_id,
                        NotificationOutbox.id == notification_id,
                    )
                )
                if notification is None:
                    return
                notification.last_error = str(exc)[:500]
                notification.locked_at = None
                if notification.attempts >= _MAX_DELIVERY_ATTEMPTS:
                    notification.status = "failed"
                else:
                    notification.status = "queued"
                    notification.available_at = datetime.now(UTC) + timedelta(
                        minutes=min(2**notification.attempts, 60)
                    )


async def _notification_email(session: Any, notification: NotificationOutbox) -> EmailMessage:
    if notification.booking_id is not None:
        record = (
            await session.execute(
                select(Booking, Guest)
                .join(
                    Guest,
                    (Guest.tenant_id == Booking.tenant_id) & (Guest.id == Booking.guest_id),
                )
                .where(
                    Booking.tenant_id == notification.tenant_id,
                    Booking.id == notification.booking_id,
                )
            )
        ).one_or_none()
        if record is None:
            raise ValueError("The booking recipient could not be found.")
        booking, guest = record
        subject, body = _booking_email(notification.event_type, booking)
    elif notification.payment_id is not None:
        record = (
            await session.execute(
                select(Payment, Guest)
                .join(
                    Guest,
                    (Guest.tenant_id == Payment.tenant_id) & (Guest.id == Payment.guest_id),
                )
                .where(
                    Payment.tenant_id == notification.tenant_id,
                    Payment.id == notification.payment_id,
                )
            )
        ).one_or_none()
        if record is None:
            raise ValueError("The payment recipient could not be found.")
        payment, guest = record
        subject = "Payment receipt"
        body = (
            f"We received your payment of {payment.amount} {payment.currency}.\n"
            f"Reference: {payment.provider_reference or payment.id}\n"
        )
    elif notification.refund_id is not None:
        record = (
            await session.execute(
                select(Refund, Payment, Guest)
                .join(
                    Payment,
                    (Payment.tenant_id == Refund.tenant_id) & (Payment.id == Refund.payment_id),
                )
                .join(
                    Guest,
                    (Guest.tenant_id == Payment.tenant_id) & (Guest.id == Payment.guest_id),
                )
                .where(
                    Refund.tenant_id == notification.tenant_id,
                    Refund.id == notification.refund_id,
                )
            )
        ).one_or_none()
        if record is None:
            raise ValueError("The refund recipient could not be found.")
        refund, payment, guest = record
        subject = "Refund confirmation"
        body = f"Your refund of {refund.amount} {refund.currency} has been confirmed.\n"
        if refund.reason:
            body += f"Reason: {refund.reason}\n"
        body += f"Original payment reference: {payment.provider_reference or payment.id}\n"
    else:
        raise ValueError("The notification has no supported source.")

    if not guest.normalized_email:
        raise ValueError("The guest does not have an email address.")
    message = EmailMessage()
    message["Subject"] = subject
    message["To"] = guest.normalized_email
    message["Message-ID"] = f"<{notification.id}@hotel-management>"
    message.set_content(body)
    return message


def _booking_email(event_type: str, booking: Booking) -> tuple[str, str]:
    if event_type == "booking_confirmation":
        subject = "Booking confirmation"
        intro = "Your booking is confirmed."
    elif event_type == "booking_cancellation":
        subject = "Booking cancellation"
        intro = "Your booking has been cancelled."
    elif event_type == "arrival_reminder":
        subject = "Your hotel arrival is tomorrow"
        intro = "This is a reminder that your stay begins tomorrow."
    else:
        raise ValueError("Unsupported booking notification event.")
    body = (
        f"{intro}\n"
        f"Booking reference: {booking.booking_code}\n"
        f"Check-in: {booking.check_in.isoformat()}\n"
        f"Check-out: {booking.check_out.isoformat()}\n"
        f"Total: {booking.total_amount} {booking.currency}\n"
    )
    return subject, body


async def _set_tenant(session: Any, tenant_id: UUID) -> None:
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )


def _system_database(session: Any, tenant_id: UUID) -> TenantDatabase:
    return TenantDatabase(
        session=session,
        context=TenantContext(user_id=UUID(int=0), tenant_id=tenant_id, company_id=None),
    )
