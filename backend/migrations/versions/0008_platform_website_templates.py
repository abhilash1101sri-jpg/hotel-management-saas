"""Enable audited platform management of versioned website templates."""

from alembic import op

revision = "0008_platform_website_templates"
down_revision = "0007_platform_subscription_plans"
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
    op.execute("ALTER TABLE website_templates ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE website_templates FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY website_templates_read ON website_templates "
        "FOR SELECT USING (true)"
    )
    op.execute(
        "CREATE POLICY website_templates_platform_insert ON website_templates "
        f"FOR INSERT WITH CHECK ({_PLATFORM_ADMIN_POLICY})"
    )
    op.execute(
        "CREATE POLICY website_templates_platform_update ON website_templates "
        f"FOR UPDATE USING ({_PLATFORM_ADMIN_POLICY}) "
        f"WITH CHECK ({_PLATFORM_ADMIN_POLICY})"
    )
    op.execute(
        "GRANT INSERT (id, code, version, name, schema, is_active) "
        "ON website_templates TO hotel_runtime"
    )
    op.execute("GRANT UPDATE (is_active) ON website_templates TO hotel_runtime")
    op.execute("REVOKE DELETE ON website_templates FROM hotel_runtime")


def downgrade() -> None:
    op.execute(
        "REVOKE INSERT (id, code, version, name, schema, is_active) "
        "ON website_templates FROM hotel_runtime"
    )
    op.execute("REVOKE UPDATE (is_active) ON website_templates FROM hotel_runtime")
    op.execute("DROP POLICY website_templates_platform_update ON website_templates")
    op.execute("DROP POLICY website_templates_platform_insert ON website_templates")
    op.execute("DROP POLICY website_templates_read ON website_templates")
    op.execute("ALTER TABLE website_templates NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE website_templates DISABLE ROW LEVEL SECURITY")
