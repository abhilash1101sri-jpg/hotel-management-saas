from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hotel_management.db.models import (
    Booking,
    BookingRoom,
    Expense,
    ExpenseCategory,
    Guest,
    GuestLedgerEntry,
    Payment,
    Property,
    Room,
)
from hotel_management.db.tenant import TenantContext

COMPANY_REPORT_TYPES = (
    "bookings_daily",
    "bookings_monthly",
    "occupancy",
    "arrivals",
    "departures",
    "revenue",
    "guest_balances",
    "expenses",
    "payments",
    "property_comparison",
)


@dataclass(frozen=True)
class CompanyReportPage:
    report_type: str
    items: list[dict[str, Any]]
    total: int
    limit: int
    offset: int
    from_date: date
    through_date: date


class CompanyReportingRepository:
    def __init__(self, session: AsyncSession, context: TenantContext) -> None:
        self._session = session
        self._tenant_id = context.tenant_id

    async def run(
        self,
        *,
        report_type: str,
        property_id: UUID | None,
        from_date: date,
        through_date: date,
        limit: int,
        offset: int,
    ) -> CompanyReportPage:
        if report_type not in COMPANY_REPORT_TYPES:
            raise ValueError("Unsupported company report.")
        if report_type == "property_comparison":
            items, total = await self._property_comparison(from_date, through_date, limit, offset)
        else:
            if property_id is None:
                raise ValueError("A property is required for this report.")
            property_record = await self._property(property_id)
            if property_record is None:
                raise LookupError("Property not found.")
            if report_type in ("bookings_daily", "bookings_monthly"):
                items, total = await self._booking_counts(
                    report_type, property_record, from_date, through_date, limit, offset
                )
            elif report_type == "occupancy":
                items, total = await self._occupancy(
                    property_record, from_date, through_date, limit, offset
                )
            elif report_type in ("arrivals", "departures"):
                items, total = await self._arrival_departure(
                    report_type, property_id, from_date, through_date, limit, offset
                )
            elif report_type == "revenue":
                items, total = await self._revenue(
                    property_record, from_date, through_date, limit, offset
                )
            elif report_type == "guest_balances":
                items, total = await self._guest_balances(
                    property_record, through_date, limit, offset
                )
            elif report_type == "expenses":
                items, total = await self._expenses(
                    property_id, from_date, through_date, limit, offset
                )
            else:
                items, total = await self._payments(
                    property_record, from_date, through_date, limit, offset
                )
        return CompanyReportPage(
            report_type=report_type,
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            from_date=from_date,
            through_date=through_date,
        )

    async def _property(self, property_id: UUID) -> Property | None:
        return await self._session.scalar(
            select(Property).where(
                Property.tenant_id == self._tenant_id,
                Property.id == property_id,
            )
        )

    @staticmethod
    def _utc_bounds(property_record: Property, start: date, end: date) -> tuple[datetime, datetime]:
        zone = ZoneInfo(property_record.timezone)
        return (
            datetime.combine(start, time.min, tzinfo=zone).astimezone(UTC),
            datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone).astimezone(UTC),
        )

    @staticmethod
    def _local_date(column: Any, property_record: Property) -> Any:
        return cast(func.timezone(property_record.timezone, column), Date)

    async def _booking_counts(
        self,
        report_type: str,
        property_record: Property,
        start: date,
        end: date,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        lower, upper = self._utc_bounds(property_record, start, end)
        local_created = self._local_date(Booking.created_at, property_record)
        period = (
            local_created
            if report_type == "bookings_daily"
            else func.date_trunc(
                "month", func.timezone(property_record.timezone, Booking.created_at)
            )
        )
        aggregate = (
            select(
                period.label("period"),
                Booking.status.label("status"),
                func.count(Booking.id).label("booking_count"),
            )
            .where(
                Booking.tenant_id == self._tenant_id,
                Booking.property_id == property_record.id,
                Booking.created_at >= lower,
                Booking.created_at < upper,
            )
            .group_by(period, Booking.status)
            .subquery()
        )
        total = await self._session.scalar(select(func.count()).select_from(aggregate))
        rows = (
            await self._session.execute(
                select(aggregate)
                .order_by(aggregate.c.period, aggregate.c.status)
                .offset(offset)
                .limit(limit)
            )
        ).mappings()
        return (
            [
                {
                    "period": row["period"].date().isoformat()
                    if isinstance(row["period"], datetime)
                    else row["period"].isoformat(),
                    "status": row["status"],
                    "booking_count": row["booking_count"],
                }
                for row in rows
            ],
            total or 0,
        )

    async def _occupancy(
        self,
        property_record: Property,
        start: date,
        end: date,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        room_count = await self._session.scalar(
            select(func.count(Room.id)).where(
                Room.tenant_id == self._tenant_id,
                Room.property_id == property_record.id,
                Room.operational_status == "active",
            )
        )
        allocated = await self._session.execute(
            select(Booking.check_in, Booking.check_out, func.count(BookingRoom.id))
            .join(
                BookingRoom,
                (BookingRoom.tenant_id == Booking.tenant_id)
                & (BookingRoom.booking_id == Booking.id),
            )
            .where(
                Booking.tenant_id == self._tenant_id,
                Booking.property_id == property_record.id,
                Booking.status.in_(("confirmed", "checked_in", "checked_out")),
                Booking.check_in <= end,
                Booking.check_out > start,
            )
            .group_by(Booking.check_in, Booking.check_out)
        )
        occupied: dict[date, int] = {}
        for check_in, check_out, units in allocated:
            current = max(check_in, start)
            last_night = min(check_out, end + timedelta(days=1))
            while current < last_night:
                occupied[current] = occupied.get(current, 0) + units
                current += timedelta(days=1)
        total = (end - start).days + 1
        dates = [start + timedelta(days=index) for index in range(total)]
        rows = [
            {
                "date": day,
                "available_rooms": room_count or 0,
                "occupied_rooms": occupied.get(day, 0),
                "occupancy_percent": (
                    (Decimal(occupied.get(day, 0)) * Decimal("100") / Decimal(room_count)).quantize(
                        Decimal("0.01")
                    )
                    if room_count
                    else Decimal("0.00")
                ),
            }
            for day in dates
        ]
        return rows[offset : offset + limit], len(rows)

    async def _arrival_departure(
        self,
        report_type: str,
        property_id: UUID,
        start: date,
        end: date,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        target_date = Booking.check_in if report_type == "arrivals" else Booking.check_out
        base = (
            select(
                Booking.id,
                Booking.booking_code,
                Booking.status,
                target_date.label("stay_date"),
                Booking.check_in,
                Booking.check_out,
                Booking.total_amount,
                Booking.currency,
                Guest.first_name,
                Guest.last_name,
                Guest.normalized_email.label("email"),
            )
            .join(
                Guest,
                (Guest.tenant_id == Booking.tenant_id) & (Guest.id == Booking.guest_id),
            )
            .where(
                Booking.tenant_id == self._tenant_id,
                Booking.property_id == property_id,
                target_date >= start,
                target_date <= end,
                Booking.status.not_in(("cancelled", "expired", "no_show")),
            )
        )
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = (
            await self._session.execute(
                base.order_by(target_date, Booking.id).offset(offset).limit(limit)
            )
        ).mappings()
        return [dict(row) for row in rows], total or 0

    async def _revenue(
        self,
        property_record: Property,
        start: date,
        end: date,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        lower, upper = self._utc_bounds(property_record, start, end)
        local_day = self._local_date(GuestLedgerEntry.occurred_at, property_record)
        aggregate = (
            select(
                local_day.label("date"),
                GuestLedgerEntry.currency,
                GuestLedgerEntry.entry_type,
                func.sum(
                    case(
                        (GuestLedgerEntry.side == "debit", GuestLedgerEntry.amount),
                        else_=-GuestLedgerEntry.amount,
                    )
                ).label("amount"),
            )
            .where(
                GuestLedgerEntry.tenant_id == self._tenant_id,
                GuestLedgerEntry.property_id == property_record.id,
                GuestLedgerEntry.occurred_at >= lower,
                GuestLedgerEntry.occurred_at < upper,
            )
            .group_by(local_day, GuestLedgerEntry.currency, GuestLedgerEntry.entry_type)
            .subquery()
        )
        total = await self._session.scalar(select(func.count()).select_from(aggregate))
        rows = (
            await self._session.execute(
                select(aggregate)
                .order_by(aggregate.c.date, aggregate.c.currency, aggregate.c.entry_type)
                .offset(offset)
                .limit(limit)
            )
        ).mappings()
        return [dict(row) for row in rows], total or 0

    async def _guest_balances(
        self,
        property_record: Property,
        through_date: date,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        _, upper = self._utc_bounds(property_record, through_date, through_date)
        aggregate = (
            select(
                GuestLedgerEntry.guest_id,
                Guest.first_name,
                Guest.last_name,
                Guest.normalized_email.label("email"),
                GuestLedgerEntry.currency,
                func.sum(
                    case(
                        (GuestLedgerEntry.side == "debit", GuestLedgerEntry.amount),
                        else_=-GuestLedgerEntry.amount,
                    )
                ).label("balance"),
            )
            .join(
                Guest,
                (Guest.tenant_id == GuestLedgerEntry.tenant_id)
                & (Guest.id == GuestLedgerEntry.guest_id),
            )
            .where(
                GuestLedgerEntry.tenant_id == self._tenant_id,
                GuestLedgerEntry.property_id == property_record.id,
                GuestLedgerEntry.occurred_at < upper,
            )
            .group_by(
                GuestLedgerEntry.guest_id,
                Guest.first_name,
                Guest.last_name,
                Guest.normalized_email,
                GuestLedgerEntry.currency,
            )
            .subquery()
        )
        total = await self._session.scalar(select(func.count()).select_from(aggregate))
        rows = (
            await self._session.execute(
                select(aggregate)
                .order_by(aggregate.c.last_name, aggregate.c.first_name, aggregate.c.currency)
                .offset(offset)
                .limit(limit)
            )
        ).mappings()
        return [dict(row) for row in rows], total or 0

    async def _expenses(
        self,
        property_id: UUID,
        start: date,
        end: date,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        base = (
            select(
                Expense.id,
                Expense.expense_date,
                Expense.description,
                Expense.amount,
                Expense.currency,
                Expense.status,
                Expense.vendor_name,
                ExpenseCategory.name.label("category"),
            )
            .join(
                ExpenseCategory,
                (ExpenseCategory.tenant_id == Expense.tenant_id)
                & (ExpenseCategory.id == Expense.category_id),
            )
            .where(
                Expense.tenant_id == self._tenant_id,
                Expense.property_id == property_id,
                Expense.expense_date >= start,
                Expense.expense_date <= end,
                Expense.status == "posted",
            )
        )
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = (
            await self._session.execute(
                base.order_by(Expense.expense_date, Expense.id).offset(offset).limit(limit)
            )
        ).mappings()
        return [dict(row) for row in rows], total or 0

    async def _payments(
        self,
        property_record: Property,
        start: date,
        end: date,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        local_paid_date = self._local_date(Payment.paid_at, property_record)
        base = (
            select(
                Payment.id,
                Payment.guest_id,
                Payment.booking_id,
                Payment.amount,
                Payment.currency,
                Payment.provider,
                Payment.provider_reference,
                Payment.status,
                Payment.paid_at,
                Guest.first_name,
                Guest.last_name,
            )
            .join(
                Guest,
                (Guest.tenant_id == Payment.tenant_id) & (Guest.id == Payment.guest_id),
            )
            .where(
                Payment.tenant_id == self._tenant_id,
                Payment.property_id == property_record.id,
                Payment.paid_at.is_not(None),
                local_paid_date >= start,
                local_paid_date <= end,
            )
        )
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = (
            await self._session.execute(
                base.order_by(Payment.paid_at, Payment.id).offset(offset).limit(limit)
            )
        ).mappings()
        return [dict(row) for row in rows], total or 0

    async def _property_comparison(
        self, start: date, end: date, limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]:
        booking_counts = (
            select(
                Booking.property_id,
                func.count(Booking.id).label("booking_count"),
                func.sum(Booking.total_amount).label("booking_value"),
                Booking.currency,
            )
            .where(
                Booking.tenant_id == self._tenant_id,
                Booking.check_in >= start,
                Booking.check_in <= end,
                Booking.status.not_in(("cancelled", "expired", "no_show")),
            )
            .group_by(Booking.property_id, Booking.currency)
            .subquery()
        )
        room_counts = (
            select(Room.property_id, func.count(Room.id).label("room_count"))
            .where(
                Room.tenant_id == self._tenant_id,
                Room.operational_status == "active",
            )
            .group_by(Room.property_id)
            .subquery()
        )
        comparison = (
            select(
                Property.id.label("property_id"),
                Property.name.label("property_name"),
                func.coalesce(room_counts.c.room_count, 0).label("room_count"),
                func.coalesce(booking_counts.c.booking_count, 0).label("booking_count"),
                booking_counts.c.booking_value,
                booking_counts.c.currency,
            )
            .outerjoin(room_counts, room_counts.c.property_id == Property.id)
            .outerjoin(booking_counts, booking_counts.c.property_id == Property.id)
            .where(Property.tenant_id == self._tenant_id)
            .subquery()
        )
        total = await self._session.scalar(select(func.count()).select_from(comparison))
        rows = (
            await self._session.execute(
                select(comparison)
                .order_by(comparison.c.property_name, comparison.c.currency)
                .offset(offset)
                .limit(limit)
            )
        ).mappings()
        return [dict(row) for row in rows], total or 0
