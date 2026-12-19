"""Add tenant-scoped report jobs and notification outbox."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0014_reporting_notifications"
down_revision = "0013_financial_ledger"
branch_labels = None
depends_on = None


_WORKER_READ_TABLES = (
    "properties",
    "rooms",
    "bookings",
    "booking_rooms",
    "guests",
    "guest_ledger_entries",
    "expenses",
    "expense_categories",
    "payments",
    "refunds",
)


def upgrade() -> None:
    op.create_table(
        "report_jobs",
        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("requester_user_id", sa.Uuid(), nullable=False),
        sa.Column("report_type", sa.String(length=40), nullable=False),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="queued",
            nullable=False,
        ),
        sa.Column("blob_key", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("transaction_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("transaction_timestamp()"),
            nullable=False,
        ),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "report_type IN ('bookings_daily', 'bookings_monthly', 'occupancy', 'arrivals', "
            "'departures', 'revenue', 'guest_balances', 'expenses', 'payments', "
            "'property_comparison')",
            name="ck_report_jobs_report_type",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'failed', 'expired')",
            name="ck_report_jobs_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requester_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_report_jobs_tenant_id_id"),
    )
    op.create_index(
        "ix_report_jobs_queue",
        "report_jobs",
        ["tenant_id", "status", "created_at"],
    )
    op.create_index(
        "ix_report_jobs_expiry",
        "report_jobs",
        ["tenant_id", "status", "expires_at"],
    )

    op.create_table(
        "notification_outbox",
        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=True),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column("refund_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="queued",
            nullable=False,
        ),
        sa.Column(
            "attempts",
            sa.SmallInteger(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("transaction_timestamp()"),
            nullable=False,
        ),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "event_type IN ('booking_confirmation', 'booking_cancellation', "
            "'payment_receipt', 'refund_confirmation', 'arrival_reminder')",
            name="ck_notification_outbox_event_type",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'sent', 'failed')",
            name="ck_notification_outbox_status",
        ),
        sa.CheckConstraint(
            "num_nonnulls(booking_id, payment_id, refund_id) = 1",
            name="ck_notification_outbox_single_source",
        ),
        sa.CheckConstraint(
            "attempts >= 0",
            name="ck_notification_outbox_attempts",
        ),
        sa.CheckConstraint(
            "(event_type IN ('booking_confirmation', 'booking_cancellation', 'arrival_reminder') "
            "AND booking_id IS NOT NULL AND payment_id IS NULL AND refund_id IS NULL) "
            "OR (event_type = 'payment_receipt' AND booking_id IS NULL "
            "AND payment_id IS NOT NULL AND refund_id IS NULL) "
            "OR (event_type = 'refund_confirmation' AND booking_id IS NULL "
            "AND payment_id IS NULL AND refund_id IS NOT NULL)",
            name="ck_notification_outbox_event_source",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_notification_outbox_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_notification_outbox_booking",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_notification_outbox_payment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "refund_id"],
            ["refunds.tenant_id", "refunds.id"],
            name="fk_notification_outbox_refund",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "id",
            name="uq_notification_outbox_tenant_id_id",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_notification_outbox_idempotency",
        ),
    )
    op.create_index(
        "ix_notification_outbox_queue",
        "notification_outbox",
        ["tenant_id", "status", "available_at"],
    )

    for table_name in ("report_jobs", "notification_outbox"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table_name} "
            "USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
        )

    op.execute(
        "CREATE POLICY tenant_worker_active_enumeration ON tenants "
        "FOR SELECT TO hotel_worker USING (status = 'active')"
    )
    op.execute("GRANT SELECT (id, status) ON tenants TO hotel_worker")
    op.execute("GRANT SELECT ON report_jobs TO hotel_runtime, hotel_worker")
    op.execute(
        "GRANT INSERT (id, tenant_id, requester_user_id, report_type, parameters, "
        "created_by_user_id) ON report_jobs TO hotel_runtime"
    )
    op.execute(
        "GRANT UPDATE (status, blob_key, error_message, locked_at, expires_at, completed_at, "
        "updated_at) ON report_jobs TO hotel_worker"
    )
    op.execute(
        "GRANT INSERT (id, tenant_id, property_id, booking_id, payment_id, refund_id, "
        "event_type, idempotency_key) ON notification_outbox TO hotel_runtime, hotel_worker"
    )
    op.execute("GRANT SELECT ON notification_outbox TO hotel_worker")
    op.execute(
        "GRANT UPDATE (status, attempts, available_at, locked_at, sent_at, last_error) "
        "ON notification_outbox TO hotel_worker"
    )
    op.execute(f"GRANT SELECT ON {', '.join(_WORKER_READ_TABLES)} TO hotel_worker")


def downgrade() -> None:
    op.execute("DROP POLICY tenant_worker_active_enumeration ON tenants")
    op.execute("REVOKE SELECT (id, status) ON tenants FROM hotel_worker")
    op.execute(f"REVOKE SELECT ON {', '.join(_WORKER_READ_TABLES)} FROM hotel_worker")
    op.execute(
        "REVOKE UPDATE (status, attempts, available_at, locked_at, sent_at, last_error) "
        "ON notification_outbox FROM hotel_worker"
    )
    op.execute("REVOKE SELECT ON notification_outbox FROM hotel_worker")
    op.execute(
        "REVOKE INSERT (id, tenant_id, property_id, booking_id, payment_id, refund_id, "
        "event_type, idempotency_key) ON notification_outbox FROM hotel_runtime, hotel_worker"
    )
    op.execute(
        "REVOKE UPDATE (status, blob_key, error_message, locked_at, expires_at, completed_at, "
        "updated_at) ON report_jobs FROM hotel_worker"
    )
    op.execute(
        "REVOKE INSERT (id, tenant_id, requester_user_id, report_type, parameters, "
        "created_by_user_id) ON report_jobs FROM hotel_runtime"
    )
    op.execute("REVOKE SELECT ON report_jobs FROM hotel_runtime, hotel_worker")

    op.drop_table("notification_outbox")
    op.drop_index("ix_report_jobs_expiry", table_name="report_jobs")
    op.drop_index("ix_report_jobs_queue", table_name="report_jobs")
    op.drop_table("report_jobs")
