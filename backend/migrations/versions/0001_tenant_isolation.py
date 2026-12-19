"""Create tenant foundation and enforce tenant isolation."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_tenant_isolation"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = (
    "companies",
    "properties",
    "guests",
    "bookings",
    "audit_logs",
)


def _uuid_column(name: str, *, primary_key: bool = False, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.Uuid(as_uuid=True),
        primary_key=primary_key,
        nullable=nullable,
        server_default=sa.text("gen_random_uuid()") if primary_key else None,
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
        sa.Column(
            "created_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
        ),
        sa.Column(
            "updated_by_user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "users",
        _uuid_column("id", primary_key=True),
        sa.Column("normalized_email", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=False),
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
        sa.UniqueConstraint("normalized_email", name="uq_users_normalized_email"),
        sa.CheckConstraint("status IN ('active', 'disabled')", name="ck_users_status"),
    )
    op.create_table(
        "tenants",
        _uuid_column("id", primary_key=True),
        sa.Column("slug", sa.String(63), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        *_audit_columns(),
        sa.UniqueConstraint("slug", name="uq_tenants_slug"),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'closed')",
            name="ck_tenants_status",
        ),
    )
    op.create_table(
        "companies",
        _uuid_column("id", primary_key=True),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("legal_name", sa.String(250), nullable=False),
        sa.Column("display_name", sa.String(250), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("tenant_id", name="uq_companies_tenant_id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_companies_tenant_id_id"),
        sa.CheckConstraint("status IN ('active', 'disabled')", name="ck_companies_status"),
    )
    op.create_table(
        "user_memberships",
        _uuid_column("id", primary_key=True),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="invited"),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "company_id"],
            ["companies.tenant_id", "companies.id"],
            name="fk_user_memberships_tenant_company",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_user_memberships_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_user_memberships_tenant_user"),
        sa.CheckConstraint(
            "status IN ('active', 'invited', 'suspended', 'removed')",
            name="ck_user_memberships_status",
        ),
    )
    op.create_table(
        "properties",
        _uuid_column("id", primary_key=True),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("slug", sa.String(63), nullable=False),
        sa.Column("name", sa.String(250), nullable=False),
        sa.Column("timezone", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "company_id"],
            ["companies.tenant_id", "companies.id"],
            name="fk_properties_tenant_company",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_properties_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "slug", name="uq_properties_tenant_slug"),
        sa.CheckConstraint(
            "status IN ('active', 'disabled', 'closed')",
            name="ck_properties_status",
        ),
    )
    op.create_table(
        "guests",
        _uuid_column("id", primary_key=True),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("first_name", sa.String(100), nullable=False),
        sa.Column("last_name", sa.String(100), nullable=False),
        sa.Column("normalized_email", sa.String(320)),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_guests_tenant_id_id"),
    )
    op.create_table(
        "bookings",
        _uuid_column("id", primary_key=True),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("property_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("guest_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("booking_code", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="held"),
        sa.Column("check_in", sa.Date(), nullable=False),
        sa.Column("check_out", sa.Date(), nullable=False),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_bookings_tenant_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "guest_id"],
            ["guests.tenant_id", "guests.id"],
            name="fk_bookings_tenant_guest",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_bookings_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "booking_code", name="uq_bookings_tenant_code"),
        sa.CheckConstraint("check_out > check_in", name="ck_bookings_dates"),
        sa.CheckConstraint(
            "status IN ('held', 'confirmed', 'checked_in', 'checked_out', 'cancelled')",
            name="ck_bookings_status",
        ),
        sa.CheckConstraint("total_amount >= 0", name="ck_bookings_total_nonnegative"),
    )
    op.create_table(
        "platform_admin_grants",
        sa.Column("user_id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column("granted_by_user_id", sa.Uuid(as_uuid=True)),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'revoked')",
            name="ck_platform_admin_grants_status",
        ),
    )
    op.create_table(
        "audit_logs",
        _uuid_column("id", primary_key=True),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True)),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(100), nullable=False),
        sa.Column("entity_id", sa.Uuid(as_uuid=True)),
        sa.Column("request_id", sa.String(128)),
        sa.Column("reason", sa.Text()),
        sa.Column(
            "details",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_audit_logs_tenant_id_id"),
    )

    op.create_index(
        "ix_user_memberships_user_status",
        "user_memberships",
        ["user_id", "status"],
    )
    op.create_index(
        "ix_properties_tenant_status",
        "properties",
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_bookings_tenant_property_checkin",
        "bookings",
        ["tenant_id", "property_id", "check_in"],
    )
    op.create_index(
        "ix_audit_logs_tenant_occurred_at",
        "audit_logs",
        ["tenant_id", "occurred_at"],
    )

    op.execute(
        """
        CREATE FUNCTION set_updated_at() RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
            NEW.updated_at = transaction_timestamp();
            RETURN NEW;
        END;
        $$
        """
    )
    for table_name in (
        "users",
        "tenants",
        "companies",
        "user_memberships",
        "properties",
        "guests",
        "bookings",
    ):
        op.execute(
            f"CREATE TRIGGER {table_name}_set_updated_at "
            f"BEFORE UPDATE ON {table_name} "
            "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )

    tenant_expression = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
    for table_name in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table_name} "
            f"USING ({tenant_expression}) WITH CHECK ({tenant_expression})"
        )

    op.execute("ALTER TABLE user_memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE user_memberships FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY membership_self_read ON user_memberships FOR SELECT "
        "USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)"
    )

    op.execute("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON tenants "
        "USING (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid) "
        "WITH CHECK (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
    )
    op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY user_self_read ON users FOR SELECT "
        "USING (id = NULLIF(current_setting('app.user_id', true), '')::uuid)"
    )
    op.execute("ALTER TABLE platform_admin_grants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform_admin_grants FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY platform_admin_self_read ON platform_admin_grants FOR SELECT "
        "USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)"
    )

    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON "
        "tenants, companies, properties, guests, bookings "
        "TO hotel_runtime"
    )
    op.execute("GRANT SELECT ON user_memberships TO hotel_runtime")
    op.execute("GRANT SELECT ON users, platform_admin_grants TO hotel_runtime")
    op.execute("GRANT SELECT, INSERT ON audit_logs TO hotel_runtime")


def downgrade() -> None:
    for table_name in (
        "users",
        "tenants",
        "companies",
        "user_memberships",
        "properties",
        "guests",
        "bookings",
    ):
        op.execute(f"DROP TRIGGER {table_name}_set_updated_at ON {table_name}")
    op.execute("DROP FUNCTION set_updated_at()")
    op.drop_table("audit_logs")
    op.drop_table("platform_admin_grants")
    op.drop_index("ix_bookings_tenant_property_checkin", table_name="bookings")
    op.drop_table("bookings")
    op.drop_index("ix_properties_tenant_status", table_name="properties")
    op.drop_table("properties")
    op.drop_table("guests")
    op.drop_index("ix_user_memberships_user_status", table_name="user_memberships")
    op.drop_table("user_memberships")
    op.drop_table("companies")
    op.drop_table("tenants")
    op.drop_table("users")
