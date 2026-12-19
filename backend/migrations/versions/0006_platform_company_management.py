"""Allow audited platform administrators to update tenant/company status."""

from alembic import op

revision = "0006_platform_company_management"
down_revision = "0005_platform_dashboard_read"
branch_labels = None
depends_on = None

_STATUS_TABLES = ("tenants", "companies")


def upgrade() -> None:
    for table_name in _STATUS_TABLES:
        op.execute(
            f"""
            CREATE POLICY platform_admin_audited_update ON {table_name}
            FOR UPDATE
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
            WITH CHECK (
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

    op.execute("REVOKE UPDATE ON tenants, companies FROM hotel_runtime")
    op.execute(
        "GRANT UPDATE (status, updated_by_user_id, updated_at) "
        "ON tenants, companies TO hotel_runtime"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE UPDATE (status, updated_by_user_id, updated_at) "
        "ON tenants, companies FROM hotel_runtime"
    )
    op.execute("GRANT UPDATE ON tenants, companies TO hotel_runtime")
    for table_name in reversed(_STATUS_TABLES):
        op.execute(f"DROP POLICY platform_admin_audited_update ON {table_name}")
