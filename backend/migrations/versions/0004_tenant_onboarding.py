"""Add permissions and policies for tenant onboarding and membership management."""

from alembic import op

revision = "0004_tenant_onboarding"
down_revision = "0003_domain_schema"
branch_labels = None
depends_on = None

_PERMISSIONS = (
    ("tenant.memberships.manage", "Manage tenant memberships", "tenant"),
    ("tenant.roles.manage", "Manage tenant roles", "tenant"),
    ("properties.read", "View properties", "properties"),
    ("properties.manage", "Manage properties", "properties"),
    ("inventory.read", "View room inventory and rates", "inventory"),
    ("inventory.manage", "Manage room inventory and rates", "inventory"),
    ("bookings.read", "View bookings", "bookings"),
    ("bookings.manage", "Manage bookings", "bookings"),
    ("finance.read", "View financial records", "finance"),
    ("finance.manage", "Manage financial records", "finance"),
    ("websites.manage", "Manage tenant websites", "websites"),
)


def upgrade() -> None:
    for code, description, module in _PERMISSIONS:
        op.execute(
            "INSERT INTO permissions (code, description, module) "
            f"VALUES ('{code}', '{description}', '{module}') "
            "ON CONFLICT (code) DO NOTHING"
        )

    op.execute(
        """
        CREATE POLICY membership_platform_admin_manage ON user_memberships
        FOR ALL
        USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND EXISTS (
                SELECT 1
                FROM platform_admin_grants AS grant_record
                WHERE grant_record.user_id =
                    NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND grant_record.status = 'active'
            )
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND EXISTS (
                SELECT 1
                FROM platform_admin_grants AS grant_record
                WHERE grant_record.user_id =
                    NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND grant_record.status = 'active'
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY membership_tenant_admin_manage ON user_memberships
        FOR ALL
        USING (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND EXISTS (
                SELECT 1
                FROM user_roles AS user_role
                JOIN role_permissions AS role_permission
                  ON role_permission.tenant_id = user_role.tenant_id
                 AND role_permission.role_id = user_role.role_id
                JOIN permissions AS permission
                  ON permission.id = role_permission.permission_id
                WHERE user_role.tenant_id = user_memberships.tenant_id
                  AND user_role.user_id =
                    NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND permission.code = 'tenant.memberships.manage'
            )
        )
        WITH CHECK (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            AND EXISTS (
                SELECT 1
                FROM user_roles AS user_role
                JOIN role_permissions AS role_permission
                  ON role_permission.tenant_id = user_role.tenant_id
                 AND role_permission.role_id = user_role.role_id
                JOIN permissions AS permission
                  ON permission.id = role_permission.permission_id
                WHERE user_role.tenant_id = user_memberships.tenant_id
                  AND user_role.user_id =
                    NULLIF(current_setting('app.user_id', true), '')::uuid
                  AND permission.code = 'tenant.memberships.manage'
            )
        )
        """
    )
    op.execute(
        "GRANT INSERT (id, tenant_id, company_id, user_id, status, joined_at, "
        "invited_by_user_id, created_by_user_id, updated_by_user_id) "
        "ON user_memberships TO hotel_runtime"
    )
    op.execute(
        "GRANT UPDATE (status, joined_at, updated_by_user_id) ON user_memberships TO hotel_runtime"
    )
    op.execute("REVOKE DELETE ON user_memberships FROM hotel_runtime")


def downgrade() -> None:
    op.execute("DROP POLICY membership_tenant_admin_manage ON user_memberships")
    op.execute("DROP POLICY membership_platform_admin_manage ON user_memberships")
    op.execute(
        "REVOKE INSERT (id, tenant_id, company_id, user_id, status, joined_at, "
        "invited_by_user_id, created_by_user_id, updated_by_user_id) "
        "ON user_memberships FROM hotel_runtime"
    )
    op.execute(
        "REVOKE UPDATE (status, joined_at, updated_by_user_id) "
        "ON user_memberships FROM hotel_runtime"
    )
