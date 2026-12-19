"""Enable audited platform management of versioned subscription plans."""

from alembic import op

revision = "0007_platform_subscription_plans"
down_revision = "0006_platform_company_management"
branch_labels = None
depends_on = None

_PLATFORM_ADMIN_POLICY = """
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
"""


def upgrade() -> None:
    op.execute("ALTER TABLE subscription_plans ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE subscription_plans FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY subscription_plans_read ON subscription_plans "
        "FOR SELECT USING (true)"
    )
    op.execute(
        "CREATE POLICY subscription_plans_platform_insert ON subscription_plans "
        f"FOR INSERT WITH CHECK ({_PLATFORM_ADMIN_POLICY})"
    )
    op.execute(
        "CREATE POLICY subscription_plans_platform_update ON subscription_plans "
        f"FOR UPDATE USING ({_PLATFORM_ADMIN_POLICY}) "
        f"WITH CHECK ({_PLATFORM_ADMIN_POLICY})"
    )
    op.execute(
        "GRANT INSERT (id, code, version, name, currency, price, billing_interval, "
        "feature_limits, is_active) ON subscription_plans TO hotel_runtime"
    )
    op.execute("GRANT UPDATE (is_active) ON subscription_plans TO hotel_runtime")
    op.execute("REVOKE DELETE ON subscription_plans FROM hotel_runtime")


def downgrade() -> None:
    op.execute(
        "REVOKE INSERT (id, code, version, name, currency, price, billing_interval, "
        "feature_limits, is_active) ON subscription_plans FROM hotel_runtime"
    )
    op.execute("REVOKE UPDATE (is_active) ON subscription_plans FROM hotel_runtime")
    op.execute("DROP POLICY subscription_plans_platform_update ON subscription_plans")
    op.execute("DROP POLICY subscription_plans_platform_insert ON subscription_plans")
    op.execute("DROP POLICY subscription_plans_read ON subscription_plans")
    op.execute("ALTER TABLE subscription_plans NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE subscription_plans DISABLE ROW LEVEL SECURITY")
