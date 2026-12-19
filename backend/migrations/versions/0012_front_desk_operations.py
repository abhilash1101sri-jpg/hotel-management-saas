"""Add room readiness, housekeeping, and maintenance operations."""

import sqlalchemy as sa
from alembic import op

revision = "0012_front_desk_operations"
down_revision = "0011_booking_engine"
branch_labels = None
depends_on = None


_PERMISSIONS = (
    ("frontdesk.read", "View arrivals and guest folios", "frontdesk"),
    ("frontdesk.manage", "Check guests in/out, assign rooms, and add charges", "frontdesk"),
    ("housekeeping.read", "View housekeeping tasks and room readiness", "housekeeping"),
    ("housekeeping.manage", "Assign and update housekeeping tasks", "housekeeping"),
    ("maintenance.read", "View room maintenance work orders", "maintenance"),
    ("maintenance.manage", "Create and update maintenance work orders", "maintenance"),
)


def upgrade() -> None:
    op.add_column(
        "rooms",
        sa.Column(
            "housekeeping_status",
            sa.Text(),
            nullable=False,
            server_default="ready",
        ),
    )
    op.create_check_constraint(
        "ck_rooms_housekeeping_status",
        "rooms",
        "housekeeping_status IN ('ready', 'dirty', 'cleaning')",
    )
    op.add_column(
        "guest_charges",
        sa.Column("idempotency_key", sa.String(200), nullable=True),
    )
    op.add_column(
        "guest_charges",
        sa.Column("idempotency_fingerprint", sa.String(64), nullable=True),
    )
    op.create_index(
        "uq_guest_charges_idempotency",
        "guest_charges",
        ["tenant_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "housekeeping_tasks",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_to_user_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
        sa.Column("priority", sa.Text(), nullable=False, server_default="normal"),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_housekeeping_tasks_tenant"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_housekeeping_tasks_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_id"],
            ["rooms.tenant_id", "rooms.property_id", "rooms.id"],
            name="fk_housekeeping_tasks_room",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "booking_id"],
            ["bookings.tenant_id", "bookings.id"],
            name="fk_housekeeping_tasks_booking",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assigned_to_user_id"],
            ["user_memberships.tenant_id", "user_memberships.user_id"],
            name="fk_housekeeping_tasks_assignee",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], name="fk_housekeeping_tasks_creator"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"], ["users.id"], name="fk_housekeeping_tasks_updater"
        ),
        sa.CheckConstraint(
            "status IN ('open', 'assigned', 'in_progress', 'completed', 'cancelled')",
            name="ck_housekeeping_tasks_status",
        ),
        sa.CheckConstraint(
            "priority IN ('normal', 'high', 'urgent')",
            name="ck_housekeeping_tasks_priority",
        ),
        sa.UniqueConstraint("tenant_id", "id", name="uq_housekeeping_tasks_tenant_id_id"),
    )
    op.create_index(
        "ix_housekeeping_tasks_property_status",
        "housekeeping_tasks",
        ["tenant_id", "property_id", "status", "created_at"],
    )
    op.create_table(
        "maintenance_work_orders",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_to_user_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "took_room_out_of_service",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
        sa.Column("priority", sa.Text(), nullable=False, server_default="normal"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_maintenance_work_orders_tenant"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id"],
            ["properties.tenant_id", "properties.id"],
            name="fk_maintenance_work_orders_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "property_id", "room_id"],
            ["rooms.tenant_id", "rooms.property_id", "rooms.id"],
            name="fk_maintenance_work_orders_room",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assigned_to_user_id"],
            ["user_memberships.tenant_id", "user_memberships.user_id"],
            name="fk_maintenance_work_orders_assignee",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], name="fk_maintenance_work_orders_creator"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"], ["users.id"], name="fk_maintenance_work_orders_updater"
        ),
        sa.CheckConstraint(
            "status IN ('open', 'assigned', 'in_progress', 'on_hold', 'completed', 'cancelled')",
            name="ck_maintenance_work_orders_status",
        ),
        sa.CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="ck_maintenance_work_orders_priority",
        ),
        sa.UniqueConstraint(
            "tenant_id", "id", name="uq_maintenance_work_orders_tenant_id_id"
        ),
    )
    op.create_index(
        "ix_maintenance_work_orders_property_status",
        "maintenance_work_orders",
        ["tenant_id", "property_id", "status", "created_at"],
    )

    for table_name in ("housekeeping_tasks", "maintenance_work_orders"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table_name} "
            "USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
        )
        op.execute(
            f"CREATE TRIGGER {table_name}_set_updated_at BEFORE UPDATE ON {table_name} "
            "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )
        op.execute(
            f"GRANT SELECT, INSERT, UPDATE ON {table_name} TO hotel_runtime"
        )

    op.execute(
        "GRANT SELECT, INSERT ON guest_charges TO hotel_runtime"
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
                    'frontdesk.read', 'frontdesk.manage',
                    'housekeeping.read', 'housekeeping.manage',
                    'maintenance.read', 'maintenance.manage'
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
        DELETE FROM role_permissions
        WHERE permission_id IN (
            SELECT id FROM permissions WHERE code IN (
                'frontdesk.read', 'frontdesk.manage',
                'housekeeping.read', 'housekeeping.manage',
                'maintenance.read', 'maintenance.manage'
            )
        )
        """
    )
    for code, _, _ in _PERMISSIONS:
        op.execute(f"DELETE FROM permissions WHERE code = '{code}'")

    for table_name in ("maintenance_work_orders", "housekeeping_tasks"):
        op.execute(f"DROP TRIGGER IF EXISTS {table_name}_set_updated_at ON {table_name}")
        op.drop_table(table_name)

    op.drop_index("uq_guest_charges_idempotency", table_name="guest_charges")
    op.drop_column("guest_charges", "idempotency_fingerprint")
    op.drop_column("guest_charges", "idempotency_key")
    op.drop_constraint("ck_rooms_housekeeping_status", "rooms", type_="check")
    op.drop_column("rooms", "housekeeping_status")
