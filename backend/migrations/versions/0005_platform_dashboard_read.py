"""Add audited read-only platform access for dashboard summaries."""

from alembic import op

revision = "0005_platform_dashboard_read"
down_revision = "0004_tenant_onboarding"
branch_labels = None
depends_on = None

_PLATFORM_READ_TABLES = (
    "tenants",
    "companies",
    "properties",
    "bookings",
    "subscriptions",
)


def upgrade() -> None:
    for table_name in _PLATFORM_READ_TABLES:
        op.execute(
            f"""
            CREATE POLICY platform_admin_audited_read ON {table_name}
            FOR SELECT
            USING (
                EXISTS (
                    SELECT 1
                    FROM platform_admin_grants AS grant_record
                    WHERE grant_record.user_id =
                        NULLIF(current_setting('app.user_id', true), '')::uuid
                      AND grant_record.status = 'active'
                )
                AND EXISTS (
                    SELECT 1
                    FROM security_audit_logs AS audit_record
                    WHERE audit_record.id =
                        NULLIF(current_setting('app.platform_audit_id', true), '')::uuid
                      AND audit_record.user_id =
                        NULLIF(current_setting('app.user_id', true), '')::uuid
                      AND audit_record.action LIKE 'platform.%'
                )
            )
            """
        )


def downgrade() -> None:
    for table_name in reversed(_PLATFORM_READ_TABLES):
        op.execute(f"DROP POLICY platform_admin_audited_read ON {table_name}")
