"""Allow tenant-scoped reads of operational staff memberships."""

from alembic import op

revision = "0021_operational_staff_rls"
down_revision = "0020_manager_property_read"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE POLICY operational_staff_read ON user_memberships
        FOR SELECT
        USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND status = 'active'
            AND EXISTS (
                SELECT 1
                FROM user_roles
                JOIN role_permissions
                  ON role_permissions.tenant_id = user_roles.tenant_id
                 AND role_permissions.role_id = user_roles.role_id
                JOIN permissions
                  ON permissions.id = role_permissions.permission_id
                WHERE user_roles.tenant_id = user_memberships.tenant_id
                  AND user_roles.user_id = user_memberships.user_id
                  AND permissions.code IN (
                      'housekeeping.task.update',
                      'maintenance.task.update'
                  )
            )
            AND NOT EXISTS (
                SELECT 1
                FROM user_roles AS owner_user_roles
                JOIN roles AS owner_roles
                  ON owner_roles.tenant_id = owner_user_roles.tenant_id
                 AND owner_roles.id = owner_user_roles.role_id
                WHERE owner_user_roles.tenant_id = user_memberships.tenant_id
                  AND owner_user_roles.user_id = user_memberships.user_id
                  AND owner_roles.code = 'tenant_owner'
            )
            AND EXISTS (
                SELECT 1
                FROM user_roles AS actor_roles
                JOIN role_permissions AS actor_role_permissions
                  ON actor_role_permissions.tenant_id = actor_roles.tenant_id
                 AND actor_role_permissions.role_id = actor_roles.role_id
                JOIN permissions AS actor_permissions
                  ON actor_permissions.id = actor_role_permissions.permission_id
                WHERE actor_roles.tenant_id = user_memberships.tenant_id
                  AND actor_roles.user_id =
                      NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND actor_permissions.code IN (
                      'housekeeping.manage',
                      'maintenance.manage'
                  )
            )
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY operational_staff_read ON user_memberships")
