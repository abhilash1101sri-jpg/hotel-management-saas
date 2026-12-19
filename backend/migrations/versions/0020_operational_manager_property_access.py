"""Allow operational managers to select tenant properties."""

from alembic import op

revision = "0020_manager_property_read"
down_revision = "0019_operational_staff_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE roles NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        DO $$
        DECLARE
            tenant_record RECORD;
        BEGIN
            FOR tenant_record IN
                SELECT DISTINCT tenant_id
                FROM roles
                WHERE code IN ('housekeeping_manager', 'maintenance_manager')
            LOOP
                PERFORM set_config('app.tenant_id', tenant_record.tenant_id::text, true);

                INSERT INTO role_permissions
                    (tenant_id, role_id, permission_id,
                     created_by_user_id, updated_by_user_id)
                SELECT roles.tenant_id, roles.id, permissions.id,
                       roles.created_by_user_id, roles.updated_by_user_id
                FROM roles
                JOIN permissions ON permissions.code = 'properties.read'
                WHERE roles.tenant_id = tenant_record.tenant_id
                  AND roles.code IN ('housekeeping_manager', 'maintenance_manager')
                ON CONFLICT (tenant_id, role_id, permission_id) DO NOTHING;
            END LOOP;
        END
        $$;
        """
    )
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute("ALTER TABLE roles NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        DELETE FROM role_permissions
        USING roles, permissions
        WHERE role_permissions.tenant_id = roles.tenant_id
          AND role_permissions.role_id = roles.id
          AND role_permissions.permission_id = permissions.id
          AND roles.code IN ('housekeeping_manager', 'maintenance_manager')
          AND permissions.code = 'properties.read'
        """
    )
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")
