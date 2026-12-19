"""Add operational staff permissions and role presets."""

from alembic import op

revision = "0019_operational_staff_roles"
down_revision = "0018_notification_conflict"
branch_labels = None
depends_on = None

_PERMISSIONS = (
    ("housekeeping.task.update", "Update assigned housekeeping tasks", "housekeeping"),
    ("maintenance.task.update", "Update assigned maintenance work orders", "maintenance"),
)

def upgrade() -> None:
    for code, description, module in _PERMISSIONS:
        op.execute(
            "INSERT INTO permissions (code, description, module) "
            f"VALUES ('{code}', '{description}', '{module}') "
            "ON CONFLICT (code) DO NOTHING"
        )

    op.execute("ALTER TABLE roles NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        DO $$
        DECLARE
            tenant_record RECORD;
            role_record RECORD;
        BEGIN
            FOR tenant_record IN
                SELECT DISTINCT tenant_id, created_by_user_id, updated_by_user_id
                FROM roles
                WHERE code = 'tenant_owner' AND is_system IS TRUE
            LOOP
                PERFORM set_config('app.tenant_id', tenant_record.tenant_id::text, true);

                INSERT INTO role_permissions
                    (tenant_id, role_id, permission_id,
                     created_by_user_id, updated_by_user_id)
                SELECT tenant_record.tenant_id, roles.id, permissions.id,
                       roles.created_by_user_id, roles.updated_by_user_id
                FROM roles
                JOIN permissions
                  ON permissions.code IN (
                    'housekeeping.task.update', 'maintenance.task.update'
                  )
                WHERE roles.tenant_id = tenant_record.tenant_id
                  AND roles.code = 'tenant_owner'
                ON CONFLICT (tenant_id, role_id, permission_id) DO NOTHING;

                FOR role_record IN
                    SELECT * FROM (VALUES
                        ('housekeeping_staff', 'Housekeeping Staff',
                         ARRAY['housekeeping.task.update']::text[]),
                        ('housekeeping_manager', 'Housekeeping Manager',
                         ARRAY['housekeeping.read', 'housekeeping.manage',
                               'housekeeping.task.update']::text[]),
                        ('maintenance_staff', 'Maintenance Staff',
                         ARRAY['maintenance.task.update']::text[]),
                        ('maintenance_manager', 'Maintenance Manager',
                         ARRAY['maintenance.read', 'maintenance.manage',
                               'maintenance.task.update']::text[])
                    ) AS role_definition(code, name, permission_codes)
                LOOP
                    INSERT INTO roles
                        (id, tenant_id, code, name, scope, is_system,
                         created_by_user_id, updated_by_user_id)
                    VALUES
                        (gen_random_uuid(), tenant_record.tenant_id, role_record.code,
                         role_record.name, 'tenant', TRUE,
                         tenant_record.created_by_user_id, tenant_record.updated_by_user_id)
                    ON CONFLICT (tenant_id, code) DO NOTHING;

                    INSERT INTO role_permissions
                        (tenant_id, role_id, permission_id,
                         created_by_user_id, updated_by_user_id)
                    SELECT tenant_record.tenant_id, roles.id, permissions.id,
                           roles.created_by_user_id, roles.updated_by_user_id
                    FROM roles
                    JOIN permissions ON permissions.code = ANY(role_record.permission_codes)
                    WHERE roles.tenant_id = tenant_record.tenant_id
                      AND roles.code = role_record.code
                    ON CONFLICT (tenant_id, role_id, permission_id) DO NOTHING;
                END LOOP;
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
        WHERE permission_id IN (
            SELECT id FROM permissions
            WHERE code IN ('housekeeping.task.update', 'maintenance.task.update')
        )
        """
    )
    op.execute(
        """
        DELETE FROM role_permissions
        WHERE role_id IN (
            SELECT id FROM roles
            WHERE code IN (
                'housekeeping_staff', 'housekeeping_manager',
                'maintenance_staff', 'maintenance_manager'
            )
        )
        """
    )
    op.execute(
        """
        DELETE FROM roles
        WHERE code IN (
            'housekeeping_staff', 'housekeeping_manager',
            'maintenance_staff', 'maintenance_manager'
        )
        """
    )
    for code, _, _ in _PERMISSIONS:
        op.execute(f"DELETE FROM permissions WHERE code = '{code}'")
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")
