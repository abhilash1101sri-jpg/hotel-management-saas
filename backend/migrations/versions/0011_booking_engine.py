"""Enable booking lifecycle, pricing policies, and idempotent booking operations."""

import sqlalchemy as sa
from alembic import op

revision = "0011_booking_engine"
down_revision = "0010_public_website_builder"
branch_labels = None
depends_on = None


_BOOKING_PERMISSIONS = (
    ("bookings.read", "View bookings, guests, and booking history", "bookings"),
    ("bookings.manage", "Create and manage bookings and offline payments", "bookings"),
)


def upgrade() -> None:
    op.drop_constraint("ck_bookings_status", "bookings", type_="check")
    op.create_check_constraint(
        "ck_bookings_status",
        "bookings",
        "status IN ('held', 'pending', 'confirmed', 'checked_in', 'checked_out', "
        "'cancelled', 'expired', 'no_show')",
    )
    op.add_column(
        "bookings",
        sa.Column("public_confirmation_token_hash", sa.String(64), nullable=True),
    )
    op.add_column(
        "payments",
        sa.Column("idempotency_fingerprint", sa.String(64), nullable=True),
    )
    op.add_column(
        "bookings",
        sa.Column("payment_method", sa.String(20), nullable=True),
    )
    op.create_check_constraint(
        "ck_bookings_payment_method",
        "bookings",
        "payment_method IS NULL OR payment_method = 'offline'",
    )
    op.add_column(
        "properties",
        sa.Column("tax_rate", sa.Numeric(5, 2), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "ck_properties_tax_rate",
        "properties",
        "tax_rate >= 0 AND tax_rate <= 100",
    )
    op.create_index(
        "ix_room_allocations_held_expiry",
        "room_allocations",
        ["tenant_id", "hold_expires_at"],
        postgresql_where=sa.text("status = 'held'"),
    )

    op.create_table(
        "booking_promotions",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("discount_type", sa.String(20), nullable=False),
        sa.Column("discount_value", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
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
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_booking_promotions_property",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "property_id", "code", name="uq_booking_promotions_code"),
        sa.CheckConstraint(
            "discount_type IN ('percentage', 'fixed')",
            name="ck_booking_promotions_discount_type",
        ),
        sa.CheckConstraint(
            "(discount_type = 'percentage' AND discount_value > 0 AND discount_value <= 100) "
            "OR (discount_type = 'fixed' AND discount_value > 0)",
            name="ck_booking_promotions_discount_value",
        ),
        sa.CheckConstraint("status IN ('active', 'disabled')", name="ck_booking_promotions_status"),
    )
    op.create_table(
        "booking_idempotency_keys",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("operation", sa.String(30), nullable=False),
        sa.Column("idempotency_key", sa.String(200), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_booking_idempotency_booking",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "operation", "idempotency_key", name="uq_booking_idempotency_key"
        ),
        sa.CheckConstraint(
            "operation IN ('create', 'offline_payment')",
            name="ck_booking_idempotency_operation",
        ),
    )

    for table_name in ("booking_promotions", "booking_idempotency_keys"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table_name} "
            "USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
        )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON booking_promotions TO hotel_runtime"
    )
    op.execute(
        "GRANT SELECT, INSERT ON booking_idempotency_keys TO hotel_runtime"
    )
    op.execute(
        "GRANT UPDATE (booking_id) ON booking_idempotency_keys TO hotel_runtime"
    )
    op.execute("GRANT UPDATE (tax_rate) ON properties TO hotel_runtime")
    op.execute(
        "GRANT UPDATE (public_confirmation_token_hash) ON bookings TO hotel_runtime"
    )
    op.execute(
        "GRANT UPDATE (idempotency_fingerprint) ON payments TO hotel_runtime"
    )
    op.execute(
        "CREATE TRIGGER booking_promotions_set_updated_at BEFORE UPDATE ON booking_promotions "
        "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
    )

    for code, description, module in _BOOKING_PERMISSIONS:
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
                  AND permissions.code IN ('bookings.read', 'bookings.manage')
                ON CONFLICT (tenant_id, role_id, permission_id) DO NOTHING;
            END LOOP;
        END
        $$
        """
    )
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute("ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE code IN ('bookings.read', 'bookings.manage'))"
    )
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")
    op.execute(
        "DELETE FROM permissions WHERE code IN ('bookings.read', 'bookings.manage')"
    )
    op.execute("DROP TRIGGER booking_promotions_set_updated_at ON booking_promotions")
    for table_name in ("booking_idempotency_keys", "booking_promotions"):
        op.execute(f"REVOKE SELECT, INSERT, UPDATE ON {table_name} FROM hotel_runtime")
        op.execute(f"DROP POLICY tenant_isolation ON {table_name}")
        op.execute(f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY")
        op.drop_table(table_name)
    op.execute("REVOKE UPDATE (tax_rate) ON properties FROM hotel_runtime")
    op.execute("REVOKE UPDATE (public_confirmation_token_hash) ON bookings FROM hotel_runtime")
    op.execute("REVOKE UPDATE (idempotency_fingerprint) ON payments FROM hotel_runtime")
    op.execute("REVOKE UPDATE (booking_id) ON booking_idempotency_keys FROM hotel_runtime")
    op.drop_index("ix_room_allocations_held_expiry", table_name="room_allocations")
    op.drop_constraint("ck_properties_tax_rate", "properties", type_="check")
    op.drop_column("properties", "tax_rate")
    op.drop_constraint("ck_bookings_payment_method", "bookings", type_="check")
    op.drop_column("bookings", "payment_method")
    op.drop_column("bookings", "public_confirmation_token_hash")
    op.drop_column("payments", "idempotency_fingerprint")
    op.drop_constraint("ck_bookings_status", "bookings", type_="check")
    op.create_check_constraint(
        "ck_bookings_status",
        "bookings",
        "status IN ('held', 'confirmed', 'checked_in', 'checked_out', 'cancelled')",
    )
