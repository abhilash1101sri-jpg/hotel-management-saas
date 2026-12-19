"""Add immutable guest ledger postings and verified webhook idempotency records."""

import sqlalchemy as sa
from alembic import op

revision = "0013_financial_ledger"
down_revision = "0012_front_desk_operations"
branch_labels = None
depends_on = None


_PERMISSIONS = (
    ("finance.read", "View guest ledgers, invoices, and financial reports", "finance"),
    ("finance.manage", "Post guest charges, discounts, and payments", "finance"),
    ("finance.refunds.manage", "Issue guest payment refunds", "finance"),
    ("finance.invoices.manage", "Create and view guest invoices", "finance"),
    ("finance.expenses.manage", "Manage property expenses and categories", "finance"),
)


def upgrade() -> None:
    op.add_column(
        "guest_charges",
        sa.Column(
            "tax_rate_snapshot",
            sa.Numeric(5, 2),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column("expenses", sa.Column("reversal_of_expense_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_expenses_reversal",
        "expenses",
        "expenses",
        ["tenant_id", "reversal_of_expense_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "uq_expenses_reversal",
        "expenses",
        ["tenant_id", "reversal_of_expense_id"],
        unique=True,
        postgresql_where=sa.text("reversal_of_expense_id IS NOT NULL"),
    )
    op.add_column("expenses", sa.Column("idempotency_key", sa.String(200), nullable=True))
    op.add_column("expenses", sa.Column("idempotency_fingerprint", sa.String(64), nullable=True))
    op.create_index(
        "uq_expenses_idempotency",
        "expenses",
        ["tenant_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.add_column("refunds", sa.Column("idempotency_key", sa.String(200)))
    op.add_column("refunds", sa.Column("idempotency_fingerprint", sa.String(64)))
    op.create_index(
        "uq_refunds_idempotency",
        "refunds",
        ["tenant_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.add_column(
        "invoice_items",
        sa.Column("guest_ledger_entry_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "invoice_items",
        sa.Column("entry_type", sa.String(30), nullable=True),
    )
    op.add_column(
        "invoice_items",
        sa.Column("is_credit", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    op.create_table(
        "guest_ledger_entries",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("guest_id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=True),
        sa.Column("booking_room_id", sa.Uuid(), nullable=True),
        sa.Column("guest_charge_id", sa.Uuid(), nullable=True),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column("refund_id", sa.Uuid(), nullable=True),
        sa.Column("entry_type", sa.String(30), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("tax_rate_snapshot", sa.Numeric(5, 2), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(200), nullable=True),
        sa.Column("idempotency_fingerprint", sa.String(64), nullable=True),
        sa.Column("reversal_of_entry_id", sa.Uuid(), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column(
            "posted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_guest_ledger_entries_tenant"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_guest_ledger_entries_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_guest_ledger_entries_guest",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_guest_ledger_entries_booking",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_room_id"],
            ["booking_rooms.tenant_id", "booking_rooms.id"],
            name="fk_guest_ledger_entries_booking_room",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "guest_charge_id"],
            ["guest_charges.tenant_id", "guest_charges.id"],
            name="fk_guest_ledger_entries_charge",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_guest_ledger_entries_payment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "refund_id"],
            ["refunds.tenant_id", "refunds.id"],
            name="fk_guest_ledger_entries_refund",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "reversal_of_entry_id"],
            ["guest_ledger_entries.tenant_id", "guest_ledger_entries.id"],
            name="fk_guest_ledger_entries_reversal",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_guest_ledger_entries_creator",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_guest_ledger_entries_tenant_id_id"),
        sa.CheckConstraint("amount > 0", name="ck_guest_ledger_entries_amount"),
        sa.CheckConstraint(
            "entry_type IN ('room_charge', 'service_charge', 'tax', 'tax_credit', 'discount', "
            "'payment', 'payment_refund', 'debit_adjustment', 'credit_adjustment')",
            name="ck_guest_ledger_entries_type",
        ),
        sa.CheckConstraint(
            "(entry_type IN ('room_charge', 'service_charge', 'tax', 'payment_refund', "
            "'debit_adjustment') AND side = 'debit') OR "
            "(entry_type IN ('tax_credit', 'discount', 'payment', 'credit_adjustment') "
            "AND side = 'credit')",
            name="ck_guest_ledger_entries_side",
        ),
        sa.CheckConstraint(
            "num_nonnulls(booking_room_id, guest_charge_id, payment_id, refund_id) <= 1",
            name="ck_guest_ledger_entries_single_source",
        ),
        sa.CheckConstraint(
            "(booking_room_id IS NOT NULL OR guest_charge_id IS NOT NULL "
            "OR payment_id IS NOT NULL OR refund_id IS NOT NULL) "
            "OR (entry_type IN ('discount', 'tax_credit', 'debit_adjustment', 'credit_adjustment') "
            "AND reason IS NOT NULL)",
            name="ck_guest_ledger_entries_source",
        ),
        sa.CheckConstraint(
            "tax_rate_snapshot IS NULL OR (tax_rate_snapshot >= 0 AND tax_rate_snapshot <= 100)",
            name="ck_guest_ledger_entries_tax_rate",
        ),
    )
    op.create_index(
        "ix_guest_ledger_entries_guest_time",
        "guest_ledger_entries",
        ["tenant_id", "guest_id", "currency", "occurred_at", "id"],
    )
    op.create_index(
        "ix_guest_ledger_entries_property_time",
        "guest_ledger_entries",
        ["tenant_id", "property_id", "currency", "occurred_at"],
    )
    op.create_index(
        "uq_guest_ledger_entries_idempotency",
        "guest_ledger_entries",
        ["tenant_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    for source_column in ("booking_room_id", "guest_charge_id", "payment_id", "refund_id"):
        op.create_index(
            f"uq_guest_ledger_entries_{source_column}_type",
            "guest_ledger_entries",
            ["tenant_id", source_column, "entry_type"],
            unique=True,
            postgresql_where=sa.text(f"{source_column} IS NOT NULL"),
        )
    op.create_index(
        "uq_guest_ledger_entries_reversal",
        "guest_ledger_entries",
        ["tenant_id", "reversal_of_entry_id"],
        unique=True,
        postgresql_where=sa.text("reversal_of_entry_id IS NOT NULL"),
    )
    op.create_foreign_key(
        "fk_invoice_items_guest_ledger_entry",
        "invoice_items",
        "guest_ledger_entries",
        ["tenant_id", "guest_ledger_entry_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_invoice_items_guest_ledger_entry",
        "invoice_items",
        ["tenant_id", "guest_ledger_entry_id"],
    )
    op.create_index(
        "ix_invoice_items_entry_type",
        "invoice_items",
        ["tenant_id", "entry_type", "guest_ledger_entry_id"],
    )

    op.create_table(
        "payment_webhook_events",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("provider_event_id", sa.String(255), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_payment_webhook_events_tenant"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_payment_webhook_events_payment",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "provider",
            "provider_event_id",
            name="uq_payment_webhook_events_provider_event",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_payment_webhook_events_tenant_id_id"),
    )

    op.execute(
        """
        DO $$
        DECLARE
            tenant RECORD;
        BEGIN
            FOR tenant IN SELECT id FROM tenants LOOP
                PERFORM set_config('app.tenant_id', tenant.id::text, true);

                INSERT INTO guest_ledger_entries
                    (tenant_id, property_id, guest_id, booking_id, booking_room_id,
                     entry_type, side, amount, currency, tax_rate_snapshot, description,
                     occurred_at, posted_at, created_by_user_id)
                SELECT br.tenant_id, b.property_id, b.guest_id, b.id, br.id,
                       'room_charge', 'debit', br.room_amount, br.currency,
                       NULLIF(br.rate_snapshot->>'tax_rate', '')::numeric,
                       'Room charges, booking line ' || br.line_number,
                       b.created_at, transaction_timestamp(), b.created_by_user_id
                FROM booking_rooms br
                JOIN bookings b ON b.tenant_id = br.tenant_id AND b.id = br.booking_id
                WHERE br.tenant_id = tenant.id
                  AND b.status IN ('confirmed', 'checked_in', 'checked_out')
                  AND br.room_amount > 0;

                INSERT INTO guest_ledger_entries
                    (tenant_id, property_id, guest_id, booking_id, booking_room_id,
                     entry_type, side, amount, currency, description, occurred_at, posted_at,
                     created_by_user_id)
                SELECT br.tenant_id, b.property_id, b.guest_id, b.id, br.id,
                       'discount', 'credit', br.discount_amount, br.currency,
                       'Booking discount, booking line ' || br.line_number,
                       b.created_at, transaction_timestamp(), b.created_by_user_id
                FROM booking_rooms br
                JOIN bookings b ON b.tenant_id = br.tenant_id AND b.id = br.booking_id
                WHERE br.tenant_id = tenant.id
                  AND b.status IN ('confirmed', 'checked_in', 'checked_out')
                  AND br.discount_amount > 0;

                INSERT INTO guest_ledger_entries
                    (tenant_id, property_id, guest_id, booking_id, booking_room_id,
                     entry_type, side, amount, currency, tax_rate_snapshot, description,
                     occurred_at, posted_at, created_by_user_id)
                SELECT br.tenant_id, b.property_id, b.guest_id, b.id, br.id,
                       'tax', 'debit', br.tax_amount, br.currency,
                       NULLIF(br.rate_snapshot->>'tax_rate', '')::numeric,
                       'Tax, booking line ' || br.line_number,
                       b.created_at, transaction_timestamp(), b.created_by_user_id
                FROM booking_rooms br
                JOIN bookings b ON b.tenant_id = br.tenant_id AND b.id = br.booking_id
                WHERE br.tenant_id = tenant.id
                  AND b.status IN ('confirmed', 'checked_in', 'checked_out')
                  AND br.tax_amount > 0;

                INSERT INTO guest_ledger_entries
                    (tenant_id, property_id, guest_id, booking_id, guest_charge_id,
                     entry_type, side, amount, currency, description, occurred_at, posted_at,
                     created_by_user_id)
                SELECT gc.tenant_id, gc.property_id, gc.guest_id, gc.booking_id, gc.id,
                       'service_charge', 'debit', round(gc.quantity * gc.unit_amount, 2),
                       gc.currency, gc.description, gc.occurred_at, transaction_timestamp(),
                       gc.created_by_user_id
                FROM guest_charges gc
                WHERE gc.tenant_id = tenant.id AND gc.status = 'posted'
                  AND round(gc.quantity * gc.unit_amount, 2) > 0;

                INSERT INTO guest_ledger_entries
                    (tenant_id, property_id, guest_id, booking_id, guest_charge_id,
                     entry_type, side, amount, currency, tax_rate_snapshot, description,
                     occurred_at, posted_at, created_by_user_id)
                SELECT gc.tenant_id, gc.property_id, gc.guest_id, gc.booking_id, gc.id,
                       'tax', 'debit', gc.tax_amount, gc.currency, gc.tax_rate_snapshot,
                       'Tax on ' || gc.description, gc.occurred_at, transaction_timestamp(),
                       gc.created_by_user_id
                FROM guest_charges gc
                WHERE gc.tenant_id = tenant.id AND gc.status = 'posted' AND gc.tax_amount > 0;

                INSERT INTO guest_ledger_entries
                    (tenant_id, property_id, guest_id, booking_id, payment_id,
                     entry_type, side, amount, currency, description, occurred_at, posted_at,
                     created_by_user_id)
                SELECT p.tenant_id, p.property_id, p.guest_id, p.booking_id, p.id,
                       'payment', 'credit', p.amount, p.currency, 'Payment received',
                       COALESCE(p.paid_at, p.created_at), transaction_timestamp(),
                       p.created_by_user_id
                FROM payments p
                WHERE p.tenant_id = tenant.id AND p.status = 'succeeded' AND p.amount > 0;

                INSERT INTO guest_ledger_entries
                    (tenant_id, property_id, guest_id, booking_id, refund_id,
                     entry_type, side, amount, currency, description, reason, occurred_at,
                     posted_at, created_by_user_id)
                SELECT r.tenant_id, p.property_id, p.guest_id, p.booking_id, r.id,
                       'payment_refund', 'debit', r.amount, r.currency,
                       'Payment refund', r.reason, COALESCE(r.refunded_at, r.created_at),
                       transaction_timestamp(), r.created_by_user_id
                FROM refunds r
                JOIN payments p ON p.tenant_id = r.tenant_id AND p.id = r.payment_id
                WHERE r.tenant_id = tenant.id AND r.status IN ('succeeded', 'refunded')
                  AND r.amount > 0;
            END LOOP;
        END
        $$
        """
    )

    for table_name in ("guest_ledger_entries", "payment_webhook_events"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table_name} "
            "USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
        )
    op.execute(
        "GRANT SELECT, INSERT ON guest_ledger_entries, payment_webhook_events TO hotel_runtime"
    )
    op.execute("REVOKE UPDATE, DELETE ON invoices, invoice_items, expenses FROM hotel_runtime")
    op.execute("REVOKE UPDATE, DELETE ON guest_ledger_entries FROM hotel_runtime")
    op.execute("REVOKE UPDATE, DELETE ON payment_webhook_events FROM hotel_runtime")
    op.execute(
        "GRANT INSERT (id, tenant_id, payment_id, provider, provider_event_id, event_type, "
        "payload_sha256, received_at) ON payment_webhook_events TO hotel_runtime"
    )

    for code, description, module in _PERMISSIONS:
        op.execute(
            "INSERT INTO permissions (code, description, module) "
            f"VALUES ('{code}', '{description}', '{module}') "
            "ON CONFLICT (code) DO NOTHING"
        )
    op.execute("ALTER TABLE roles NO FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        DO $$
        DECLARE
            owner_tenant RECORD;
        BEGIN
            FOR owner_tenant IN
                SELECT DISTINCT tenant_id
                FROM roles
                WHERE code = 'tenant_owner' AND is_system IS TRUE
            LOOP
                PERFORM set_config('app.tenant_id', owner_tenant.tenant_id::text, true);
                INSERT INTO role_permissions
                    (tenant_id, role_id, permission_id, created_by_user_id, updated_by_user_id)
                SELECT roles.tenant_id, roles.id, permissions.id,
                       roles.created_by_user_id, roles.updated_by_user_id
                FROM roles
                CROSS JOIN permissions
                WHERE roles.tenant_id = owner_tenant.tenant_id
                  AND roles.code = 'tenant_owner'
                  AND roles.is_system IS TRUE
                  AND permissions.code IN (
                    'finance.read', 'finance.manage', 'finance.refunds.manage',
                    'finance.invoices.manage', 'finance.expenses.manage'
                  )
                ON CONFLICT (tenant_id, role_id, permission_id) DO NOTHING;
            END LOOP;
        END
        $$
        """
    )
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM guest_ledger_entries)
               OR EXISTS (SELECT 1 FROM payment_webhook_events) THEN
                RAISE EXCEPTION
                    'Cannot downgrade financial ledger migration while financial records exist';
            END IF;
        END
        $$
        """
    )
    op.execute("ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles NO FORCE ROW LEVEL SECURITY")
    op.execute("GRANT UPDATE ON invoices, invoice_items, expenses TO hotel_runtime")
    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE code IN "
        "('finance.read', 'finance.manage', 'finance.refunds.manage', "
        "'finance.invoices.manage', 'finance.expenses.manage'))"
    )
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")
    for code, _, _ in _PERMISSIONS:
        op.execute(f"DELETE FROM permissions WHERE code = '{code}'")

    op.drop_table("payment_webhook_events")
    op.drop_index("ix_invoice_items_entry_type", table_name="invoice_items")
    op.drop_constraint("uq_invoice_items_guest_ledger_entry", "invoice_items", type_="unique")
    op.drop_constraint("fk_invoice_items_guest_ledger_entry", "invoice_items", type_="foreignkey")
    op.drop_column("invoice_items", "is_credit")
    op.drop_column("invoice_items", "entry_type")
    op.drop_column("invoice_items", "guest_ledger_entry_id")
    op.drop_table("guest_ledger_entries")
    op.drop_index("uq_expenses_reversal", table_name="expenses")
    op.drop_constraint("fk_expenses_reversal", "expenses", type_="foreignkey")
    op.drop_column("expenses", "reversal_of_expense_id")
    op.drop_index("uq_expenses_idempotency", table_name="expenses")
    op.drop_column("expenses", "idempotency_fingerprint")
    op.drop_column("expenses", "idempotency_key")
    op.drop_index("uq_refunds_idempotency", table_name="refunds")
    op.drop_column("refunds", "idempotency_fingerprint")
    op.drop_column("refunds", "idempotency_key")
    op.drop_column("guest_charges", "tax_rate_snapshot")
