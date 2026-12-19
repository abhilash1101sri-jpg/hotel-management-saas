"""Add the approved hotel, booking, finance, subscription, and website schema."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_domain_schema"
down_revision = "0002_auth_rbac"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column(
        "id",
        sa.Uuid(),
        primary_key=True,
        nullable=False,
        server_default=sa.text("gen_random_uuid()"),
    )


def _tenant_id() -> sa.Column:
    return sa.Column(
        "tenant_id",
        sa.Uuid(),
        sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
    )


def _audit_columns() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("updated_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
    ]


def _event_columns() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
    ]


def upgrade() -> None:
    op.add_column("companies", sa.Column("tax_identifier", sa.Text()))
    op.add_column("companies", sa.Column("billing_email", sa.Text()))
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True)))
    op.add_column("user_memberships", sa.Column("joined_at", sa.DateTime(timezone=True)))
    op.add_column(
        "user_memberships",
        sa.Column("invited_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
    )
    op.add_column(
        "properties", sa.Column("currency", sa.CHAR(3), nullable=False, server_default="USD")
    )
    op.add_column("properties", sa.Column("address_line1", sa.Text()))
    op.add_column("properties", sa.Column("address_line2", sa.Text()))
    op.add_column("properties", sa.Column("city", sa.Text()))
    op.add_column("properties", sa.Column("region", sa.Text()))
    op.add_column("properties", sa.Column("postal_code", sa.Text()))
    op.add_column("properties", sa.Column("country_code", sa.CHAR(2)))
    op.add_column("guests", sa.Column("phone", sa.Text()))
    op.add_column("guests", sa.Column("preferred_locale", sa.Text()))
    op.add_column(
        "bookings", sa.Column("adult_count", sa.SmallInteger(), nullable=False, server_default="1")
    )
    op.add_column(
        "bookings", sa.Column("child_count", sa.SmallInteger(), nullable=False, server_default="0")
    )
    op.add_column(
        "bookings", sa.Column("source", sa.Text(), nullable=False, server_default="direct")
    )
    op.add_column("bookings", sa.Column("special_requests", sa.Text()))
    op.create_unique_constraint(
        "uq_bookings_tenant_id_property",
        "bookings",
        ["tenant_id", "id", "property_id"],
    )
    op.create_check_constraint(
        "ck_bookings_guest_counts",
        "bookings",
        "adult_count >= 0 AND child_count >= 0",
    )
    op.alter_column(
        "bookings",
        "currency",
        existing_type=sa.String(3),
        type_=sa.CHAR(3),
        postgresql_using="currency::char(3)",
    )

    op.add_column("roles", sa.Column("scope", sa.Text(), nullable=False, server_default="tenant"))
    op.add_column(
        "roles", sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.create_check_constraint(
        "ck_roles_scope",
        "roles",
        "scope = 'tenant' AND tenant_id IS NOT NULL",
    )
    op.add_column(
        "permissions", sa.Column("module", sa.Text(), nullable=False, server_default="platform")
    )
    op.add_column(
        "refresh_tokens",
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
    )
    op.add_column(
        "refresh_tokens",
        sa.Column(
            "replaced_by_token_id",
            sa.Uuid(),
            sa.ForeignKey("refresh_tokens.id", ondelete="RESTRICT"),
        ),
    )
    op.create_index(
        "ix_refresh_tokens_user_expiry",
        "refresh_tokens",
        ["user_id", "expires_at"],
    )
    op.create_index(
        "ix_refresh_tokens_unrevoked",
        "refresh_tokens",
        ["user_id", "expires_at"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "subscription_plans",
        _id(),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("billing_interval", sa.Text(), nullable=False),
        sa.Column("feature_limits", postgresql.JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.UniqueConstraint("code", "version", name="uq_subscription_plans_code_version"),
        sa.CheckConstraint("version > 0", name="ck_subscription_plans_version"),
        sa.CheckConstraint("price >= 0", name="ck_subscription_plans_price"),
    )
    op.create_table(
        "subscriptions",
        _id(),
        _tenant_id(),
        sa.Column(
            "plan_id",
            sa.Uuid(),
            sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("external_subscription_id", sa.Text()),
        *_audit_columns(),
        sa.UniqueConstraint("tenant_id", "id", name="uq_subscriptions_tenant_id_id"),
        sa.CheckConstraint(
            "status IN ('trialing', 'active', 'past_due', 'cancelled', 'expired')",
            name="ck_subscriptions_status",
        ),
        sa.CheckConstraint(
            "current_period_end > current_period_start",
            name="ck_subscriptions_period",
        ),
    )
    op.create_index(
        "uq_subscriptions_current_per_tenant",
        "subscriptions",
        ["tenant_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('trialing', 'active', 'past_due')"),
    )
    op.create_index(
        "ix_subscriptions_tenant_status_period",
        "subscriptions",
        ["tenant_id", "status", "current_period_end"],
    )
    op.create_index(
        "uq_subscriptions_external_id",
        "subscriptions",
        ["tenant_id", "external_subscription_id"],
        unique=True,
        postgresql_where=sa.text("external_subscription_id IS NOT NULL"),
    )

    op.create_table(
        "room_types",
        _id(),
        _tenant_id(),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("max_occupancy", sa.SmallInteger(), nullable=False),
        sa.Column("base_occupancy", sa.SmallInteger(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        *_audit_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_room_types_tenant_property",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_room_types_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "property_id", "id", name="uq_room_types_property_id"),
        sa.UniqueConstraint("tenant_id", "property_id", "code", name="uq_room_types_property_code"),
        sa.CheckConstraint(
            "max_occupancy >= base_occupancy AND base_occupancy > 0", name="ck_room_types_occupancy"
        ),
        sa.CheckConstraint("status IN ('active', 'disabled')", name="ck_room_types_status"),
    )
    op.create_index("ix_room_types_tenant_property", "room_types", ["tenant_id", "property_id"])
    op.create_table(
        "rooms",
        _id(),
        _tenant_id(),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("room_type_id", sa.Uuid(), nullable=False),
        sa.Column("room_number", sa.Text(), nullable=False),
        sa.Column("floor_label", sa.Text()),
        sa.Column("operational_status", sa.Text(), nullable=False, server_default="active"),
        *_audit_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_type_id"],
            ["room_types.tenant_id", "room_types.property_id", "room_types.id"],
            name="fk_rooms_tenant_property_room_type",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_rooms_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "property_id", "id", name="uq_rooms_property_id"),
        sa.UniqueConstraint(
            "tenant_id", "property_id", "id", "room_type_id", name="uq_rooms_property_room_type"
        ),
        sa.UniqueConstraint(
            "tenant_id", "property_id", "room_number", name="uq_rooms_property_number"
        ),
        sa.CheckConstraint(
            "operational_status IN ('active', 'out_of_service', 'maintenance', 'retired')",
            name="ck_rooms_operational_status",
        ),
    )
    op.create_index(
        "ix_rooms_tenant_property_status",
        "rooms",
        ["tenant_id", "property_id", "operational_status"],
    )

    op.create_table(
        "facilities",
        _id(),
        _tenant_id(),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text()),
        *_audit_columns(),
        sa.UniqueConstraint("tenant_id", "id", name="uq_facilities_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "code", name="uq_facilities_tenant_code"),
    )
    op.create_table(
        "property_facilities",
        _tenant_id(),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("facility_id", sa.Uuid(), nullable=False),
        sa.Column(
            "details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_property_facilities_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "facility_id"],
            ["facilities.tenant_id", "facilities.id"],
            name="fk_property_facilities_facility",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "property_id", "facility_id"),
    )

    op.create_table(
        "room_rate_plans",
        _id(),
        _tenant_id(),
        sa.Column("room_type_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("refundable", sa.Boolean(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        *_audit_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "room_type_id"],
            ["room_types.tenant_id", "room_types.id"],
            name="fk_room_rate_plans_room_type",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_room_rate_plans_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "room_type_id", "code", name="uq_room_rate_plans_code"),
        sa.CheckConstraint("status IN ('active', 'disabled')", name="ck_room_rate_plans_status"),
    )
    op.create_table(
        "room_rate_calendar",
        _id(),
        _tenant_id(),
        sa.Column("room_rate_plan_id", sa.Uuid(), nullable=False),
        sa.Column("stay_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("minimum_stay", sa.SmallInteger()),
        sa.Column("is_closed", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_audit_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "room_rate_plan_id"],
            ["room_rate_plans.tenant_id", "room_rate_plans.id"],
            name="fk_room_rate_calendar_plan",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "room_rate_plan_id", "stay_date", name="uq_room_rate_calendar_plan_date"
        ),
        sa.CheckConstraint("amount >= 0", name="ck_room_rate_calendar_amount"),
        sa.CheckConstraint(
            "minimum_stay IS NULL OR minimum_stay > 0", name="ck_room_rate_calendar_minimum_stay"
        ),
    )

    op.create_table(
        "booking_rooms",
        _id(),
        _tenant_id(),
        sa.Column("booking_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("room_type_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.SmallInteger(), nullable=False),
        sa.Column("adults", sa.SmallInteger(), nullable=False),
        sa.Column("children", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("room_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("rate_snapshot", postgresql.JSONB(), nullable=False),
        *_audit_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_id", "property_id"],
            ["bookings.tenant_id", "bookings.id", "bookings.property_id"],
            name="fk_booking_rooms_booking_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_type_id"],
            ["room_types.tenant_id", "room_types.property_id", "room_types.id"],
            name="fk_booking_rooms_property_room_type",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_booking_rooms_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "id",
            "property_id",
            "room_type_id",
            name="uq_booking_rooms_allocation_target",
        ),
        sa.UniqueConstraint("tenant_id", "booking_id", "line_number", name="uq_booking_rooms_line"),
        sa.CheckConstraint(
            "line_number > 0 AND adults >= 0 AND children >= 0",
            name="ck_booking_rooms_guest_counts",
        ),
        sa.CheckConstraint(
            "room_amount >= 0 AND tax_amount >= 0 AND discount_amount >= 0",
            name="ck_booking_rooms_amounts",
        ),
    )
    op.create_table(
        "room_allocations",
        _id(),
        _tenant_id(),
        sa.Column("booking_room_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("room_type_id", sa.Uuid(), nullable=False),
        sa.Column("check_in", sa.Date(), nullable=False),
        sa.Column("check_out", sa.Date(), nullable=False),
        sa.Column(
            "stay",
            postgresql.DATERANGE(),
            sa.Computed("daterange(check_in, check_out, '[)')", persisted=True),
        ),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("hold_expires_at", sa.DateTime(timezone=True)),
        sa.Column("released_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_room_id", "property_id", "room_type_id"],
            [
                "booking_rooms.tenant_id",
                "booking_rooms.id",
                "booking_rooms.property_id",
                "booking_rooms.room_type_id",
            ],
            name="fk_room_allocations_booking_room",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_id", "room_type_id"],
            ["rooms.tenant_id", "rooms.property_id", "rooms.id", "rooms.room_type_id"],
            name="fk_room_allocations_room",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_room_allocations_tenant_id_id"),
        sa.CheckConstraint("check_out > check_in", name="ck_room_allocations_dates"),
        sa.CheckConstraint(
            "status IN ('held', 'confirmed', 'checked_in', 'released', 'expired')",
            name="ck_room_allocations_status",
        ),
        sa.CheckConstraint(
            "status != 'held' OR hold_expires_at IS NOT NULL",
            name="ck_room_allocations_hold_expiry",
        ),
    )
    op.create_index(
        "uq_room_allocations_active_booking_room",
        "room_allocations",
        ["tenant_id", "booking_room_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('held', 'confirmed', 'checked_in')"),
    )
    op.create_index(
        "ix_room_allocations_tenant_booking_room",
        "room_allocations",
        ["tenant_id", "booking_room_id"],
    )
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute(
        "ALTER TABLE room_allocations ADD CONSTRAINT ex_room_allocations_no_overlap "
        "EXCLUDE USING gist (tenant_id WITH =, room_id WITH =, stay WITH &&) "
        "WHERE (status IN ('held', 'confirmed', 'checked_in'))"
    )

    op.create_table(
        "booking_status_history",
        _id(),
        _tenant_id(),
        sa.Column("booking_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("from_status", sa.Text()),
        sa.Column("to_status", sa.Text(), nullable=False),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column("actor_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("reason", sa.Text()),
        sa.Column(
            "metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_booking_status_history_booking",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "booking_id", "sequence_no", name="uq_booking_status_history_sequence"
        ),
    )
    op.execute(
        "CREATE INDEX ix_booking_status_history_sequence "
        "ON booking_status_history (tenant_id, booking_id, sequence_no DESC)"
    )
    op.create_table(
        "checkin_records",
        _id(),
        _tenant_id(),
        sa.Column("booking_room_id", sa.Uuid(), nullable=False),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("guest_id", sa.Uuid()),
        sa.Column("actor_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("notes", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_room_id"],
            ["booking_rooms.tenant_id", "booking_rooms.id"],
            name="fk_checkin_records_booking_room",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_checkin_records_guest",
            ondelete="RESTRICT",
        ),
    )
    op.create_table(
        "checkout_records",
        _id(),
        _tenant_id(),
        sa.Column("booking_room_id", sa.Uuid(), nullable=False),
        sa.Column("checked_out_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("notes", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_room_id"],
            ["booking_rooms.tenant_id", "booking_rooms.id"],
            name="fk_checkout_records_booking_room",
            ondelete="RESTRICT",
        ),
    )

    op.create_table(
        "guest_charges",
        _id(),
        _tenant_id(),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("guest_id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid()),
        sa.Column("charge_code", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 3), nullable=False),
        sa.Column("unit_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        *_event_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_guest_charges_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_guest_charges_guest",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_guest_charges_booking",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_guest_charges_tenant_id_id"),
        sa.CheckConstraint(
            "quantity > 0 AND unit_amount >= 0 AND tax_amount >= 0", name="ck_guest_charges_amounts"
        ),
    )
    op.create_index(
        "ix_guest_charges_booking_time", "guest_charges", ["tenant_id", "booking_id", "occurred_at"]
    )

    op.create_table(
        "invoices",
        _id(),
        _tenant_id(),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("guest_id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid()),
        sa.Column("invoice_number", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True)),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax_total", sa.Numeric(12, 2), nullable=False),
        sa.Column("total", sa.Numeric(12, 2), nullable=False),
        *_audit_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_invoices_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_invoices_guest",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_invoices_booking",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_invoices_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "invoice_number", name="uq_invoices_number"),
        sa.CheckConstraint(
            "subtotal >= 0 AND tax_total >= 0 AND total >= 0", name="ck_invoices_amounts"
        ),
    )
    op.create_index("ix_invoices_guest_issued", "invoices", ["tenant_id", "guest_id", "issued_at"])
    op.create_table(
        "payments",
        _id(),
        _tenant_id(),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("guest_id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid()),
        sa.Column("invoice_id", sa.Uuid()),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("provider_reference", sa.Text()),
        sa.Column("idempotency_key", sa.Text()),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        *_event_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_payments_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_payments_guest",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_payments_booking",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_payments_invoice",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_payments_tenant_id_id"),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount"),
    )
    op.create_index(
        "uq_payments_provider_reference",
        "payments",
        ["tenant_id", "provider", "provider_reference"],
        unique=True,
        postgresql_where=sa.text("provider_reference IS NOT NULL"),
    )
    op.create_index(
        "uq_payments_idempotency",
        "payments",
        ["tenant_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "ix_payments_booking_created", "payments", ["tenant_id", "booking_id", "created_at"]
    )

    op.create_table(
        "refunds",
        _id(),
        _tenant_id(),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("provider_reference", sa.Text()),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("refunded_at", sa.DateTime(timezone=True)),
        *_event_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_refunds_payment",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_refunds_tenant_id_id"),
        sa.CheckConstraint("amount > 0", name="ck_refunds_amount"),
    )
    op.create_index(
        "uq_refunds_provider_reference",
        "refunds",
        ["tenant_id", "provider", "provider_reference"],
        unique=True,
        postgresql_where=sa.text("provider_reference IS NOT NULL"),
    )
    op.create_index(
        "ix_refunds_payment_created", "refunds", ["tenant_id", "payment_id", "created_at"]
    )

    op.create_table(
        "invoice_items",
        _id(),
        _tenant_id(),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("guest_charge_id", sa.Uuid()),
        sa.Column("line_number", sa.SmallInteger(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 3), nullable=False),
        sa.Column("unit_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        *_event_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_invoice_items_invoice",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "guest_charge_id"],
            ["guest_charges.tenant_id", "guest_charges.id"],
            name="fk_invoice_items_guest_charge",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_invoice_items_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "invoice_id", "line_number", name="uq_invoice_items_line"),
        sa.CheckConstraint(
            "line_number > 0 AND quantity > 0 AND unit_amount >= 0 AND tax_amount >= 0",
            name="ck_invoice_items_amounts",
        ),
    )
    op.create_index("ix_invoice_items_invoice", "invoice_items", ["tenant_id", "invoice_id"])

    op.create_table(
        "expense_categories",
        _id(),
        _tenant_id(),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_audit_columns(),
        sa.UniqueConstraint("tenant_id", "id", name="uq_expense_categories_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "code", name="uq_expense_categories_code"),
    )
    op.create_table(
        "expenses",
        _id(),
        _tenant_id(),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("vendor_name", sa.Text()),
        sa.Column("reference", sa.Text()),
        sa.Column("status", sa.Text(), nullable=False),
        *_audit_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_expenses_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "category_id"],
            ["expense_categories.tenant_id", "expense_categories.id"],
            name="fk_expenses_category",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_expenses_tenant_id_id"),
        sa.CheckConstraint("amount >= 0", name="ck_expenses_amount"),
    )
    op.create_index(
        "ix_expenses_property_date", "expenses", ["tenant_id", "property_id", "expense_date"]
    )
    op.create_index(
        "ix_expenses_category_date", "expenses", ["tenant_id", "category_id", "expense_date"]
    )

    op.create_table(
        "website_templates",
        _id(),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("schema", postgresql.JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.UniqueConstraint("code", "version", name="uq_website_templates_code_version"),
        sa.CheckConstraint("version > 0", name="ck_website_templates_version"),
    )
    op.create_table(
        "tenant_websites",
        _id(),
        _tenant_id(),
        sa.Column(
            "template_id",
            sa.Uuid(),
            sa.ForeignKey("website_templates.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("domain", sa.Text()),
        sa.Column("status", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("draft_version_id", sa.Uuid()),
        sa.Column("published_version_id", sa.Uuid()),
        *_audit_columns(),
        sa.UniqueConstraint("tenant_id", "id", name="uq_tenant_websites_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "domain", name="uq_tenant_websites_domain"),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'disabled')", name="ck_tenant_websites_status"
        ),
    )
    op.create_table(
        "website_versions",
        _id(),
        _tenant_id(),
        sa.Column("website_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("content", postgresql.JSONB(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "website_id"],
            ["tenant_websites.tenant_id", "tenant_websites.id"],
            name="fk_website_versions_website",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "website_id", "id", name="uq_website_versions_website_id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_website_versions_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "website_id", "version_number", name="uq_website_versions_number"
        ),
        sa.CheckConstraint(
            "version_number > 0 AND status IN ('draft', 'published', 'archived')",
            name="ck_website_versions_status",
        ),
    )
    op.execute(
        "CREATE INDEX ix_website_versions_status_version "
        "ON website_versions (tenant_id, website_id, status, version_number DESC)"
    )
    op.create_table(
        "website_media",
        _id(),
        _tenant_id(),
        sa.Column("website_version_id", sa.Uuid(), nullable=False),
        sa.Column("blob_key", sa.Text(), nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("alt_text", sa.Text()),
        sa.Column("byte_length", sa.BigInteger(), nullable=False),
        *_event_columns(),
        sa.ForeignKeyConstraint(
            ["tenant_id", "website_version_id"],
            ["website_versions.tenant_id", "website_versions.id"],
            name="fk_website_media_version",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "website_version_id", "blob_key", name="uq_website_media_blob_key"
        ),
        sa.CheckConstraint("byte_length >= 0", name="ck_website_media_byte_length"),
    )
    op.create_index(
        "ix_website_media_version", "website_media", ["tenant_id", "website_version_id"]
    )
    op.create_foreign_key(
        "fk_tenant_websites_draft_version",
        "tenant_websites",
        "website_versions",
        ["tenant_id", "id", "draft_version_id"],
        ["tenant_id", "website_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )
    op.create_foreign_key(
        "fk_tenant_websites_published_version",
        "tenant_websites",
        "website_versions",
        ["tenant_id", "id", "published_version_id"],
        ["tenant_id", "website_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    tenant_tables = (
        "subscriptions",
        "room_types",
        "rooms",
        "facilities",
        "property_facilities",
        "room_rate_plans",
        "room_rate_calendar",
        "booking_rooms",
        "room_allocations",
        "booking_status_history",
        "checkin_records",
        "checkout_records",
        "guest_charges",
        "invoices",
        "payments",
        "refunds",
        "invoice_items",
        "expense_categories",
        "expenses",
        "tenant_websites",
        "website_versions",
        "website_media",
    )
    for table_name in tenant_tables:
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table_name} "
            "USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
        )

    mutable_tables = (
        "subscriptions",
        "room_types",
        "rooms",
        "facilities",
        "room_rate_plans",
        "room_rate_calendar",
        "booking_rooms",
        "invoices",
        "expense_categories",
        "expenses",
        "tenant_websites",
    )
    for table_name in mutable_tables:
        op.execute(
            f"CREATE TRIGGER {table_name}_set_updated_at BEFORE UPDATE ON {table_name} "
            "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )

    op.execute("GRANT SELECT, INSERT, UPDATE ON " + ", ".join(tenant_tables) + " TO hotel_runtime")
    op.execute(
        "REVOKE UPDATE ON booking_status_history, checkin_records, checkout_records, "
        "website_versions, website_media FROM hotel_runtime"
    )
    op.execute(
        "REVOKE DELETE ON companies, bookings, subscriptions, guest_charges, payments, refunds, "
        "invoices, invoice_items, expenses FROM hotel_runtime"
    )
    op.execute("GRANT SELECT ON subscription_plans, website_templates TO hotel_runtime")
    op.execute("GRANT SELECT ON user_memberships TO hotel_runtime")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON roles, user_roles, role_permissions TO hotel_runtime"
    )
    op.execute(
        "GRANT SELECT, INSERT ON booking_status_history, checkin_records, checkout_records "
        "TO hotel_runtime"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS tenant_websites_set_updated_at ON tenant_websites")
    op.execute("DROP TRIGGER IF EXISTS expenses_set_updated_at ON expenses")
    op.execute("DROP TRIGGER IF EXISTS expense_categories_set_updated_at ON expense_categories")
    op.execute("DROP TRIGGER IF EXISTS invoices_set_updated_at ON invoices")
    op.execute("DROP TRIGGER IF EXISTS booking_rooms_set_updated_at ON booking_rooms")
    op.execute("DROP TRIGGER IF EXISTS room_rate_calendar_set_updated_at ON room_rate_calendar")
    op.execute("DROP TRIGGER IF EXISTS room_rate_plans_set_updated_at ON room_rate_plans")
    op.execute("DROP TRIGGER IF EXISTS facilities_set_updated_at ON facilities")
    op.execute("DROP TRIGGER IF EXISTS rooms_set_updated_at ON rooms")
    op.execute("DROP TRIGGER IF EXISTS room_types_set_updated_at ON room_types")
    op.execute("DROP TRIGGER IF EXISTS subscriptions_set_updated_at ON subscriptions")
    op.drop_constraint(
        "fk_tenant_websites_published_version", "tenant_websites", type_="foreignkey"
    )
    op.drop_constraint("fk_tenant_websites_draft_version", "tenant_websites", type_="foreignkey")
    for table_name in (
        "website_media",
        "website_versions",
        "tenant_websites",
        "expenses",
        "expense_categories",
        "invoice_items",
        "refunds",
        "payments",
        "invoices",
        "guest_charges",
        "checkout_records",
        "checkin_records",
        "booking_status_history",
        "room_allocations",
        "booking_rooms",
        "room_rate_calendar",
        "room_rate_plans",
        "property_facilities",
        "facilities",
        "rooms",
        "room_types",
        "subscriptions",
        "website_templates",
        "subscription_plans",
    ):
        op.drop_table(table_name)
    op.drop_index("ix_refresh_tokens_unrevoked", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_user_expiry", table_name="refresh_tokens")
    op.drop_column("refresh_tokens", "replaced_by_token_id")
    op.drop_column("refresh_tokens", "issued_at")
    op.drop_column("permissions", "module")
    op.drop_constraint("ck_roles_scope", "roles", type_="check")
    op.drop_column("roles", "is_system")
    op.drop_column("roles", "scope")
    op.drop_constraint("ck_bookings_guest_counts", "bookings", type_="check")
    op.drop_constraint("uq_bookings_tenant_id_property", "bookings", type_="unique")
    op.alter_column(
        "bookings",
        "currency",
        existing_type=sa.CHAR(3),
        type_=sa.String(3),
        postgresql_using="currency::varchar(3)",
    )
    op.drop_column("bookings", "special_requests")
    op.drop_column("bookings", "source")
    op.drop_column("bookings", "child_count")
    op.drop_column("bookings", "adult_count")
    for column in (
        "country_code",
        "postal_code",
        "region",
        "city",
        "address_line2",
        "address_line1",
        "currency",
    ):
        op.drop_column("properties", column)
    op.drop_column("guests", "preferred_locale")
    op.drop_column("guests", "phone")
    op.drop_column("user_memberships", "invited_by_user_id")
    op.drop_column("user_memberships", "joined_at")
    op.drop_column("users", "email_verified_at")
    op.drop_column("companies", "billing_email")
    op.drop_column("companies", "tax_identifier")
