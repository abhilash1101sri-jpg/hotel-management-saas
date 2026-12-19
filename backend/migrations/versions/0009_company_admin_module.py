"""Add company branding, property arrival times, and company-admin permissions."""

import sqlalchemy as sa
from alembic import op

revision = "0009_company_admin_module"
down_revision = "0008_platform_website_templates"
branch_labels = None
depends_on = None

_NEW_PERMISSIONS = (
    ("company.profile.read", "View company profile and branding", "company"),
    ("company.profile.manage", "Manage company profile and branding", "company"),
    ("facilities.manage", "Manage property facilities", "facilities"),
    ("rates.manage", "Manage room rate plans and calendars", "rates"),
)


def upgrade() -> None:
    op.add_column("companies", sa.Column("logo_url", sa.Text()))
    op.add_column("companies", sa.Column("brand_primary_color", sa.String(7)))
    op.add_column("companies", sa.Column("brand_accent_color", sa.String(7)))
    op.create_check_constraint(
        "ck_companies_brand_colors",
        "companies",
        "(brand_primary_color IS NULL OR brand_primary_color ~ '^#[0-9A-Fa-f]{6}$') "
        "AND (brand_accent_color IS NULL OR brand_accent_color ~ '^#[0-9A-Fa-f]{6}$')",
    )
    op.add_column(
        "properties",
        sa.Column(
            "check_in_time",
            sa.Time(),
            nullable=False,
            server_default=sa.text("'15:00:00'"),
        ),
    )
    op.execute(
        "GRANT UPDATE (legal_name, display_name, tax_identifier, billing_email, logo_url, "
        "brand_primary_color, brand_accent_color, updated_by_user_id, updated_at) "
        "ON companies TO hotel_runtime"
    )
    op.execute("GRANT DELETE ON property_facilities TO hotel_runtime")
    op.add_column(
        "properties",
        sa.Column(
            "check_out_time",
            sa.Time(),
            nullable=False,
            server_default=sa.text("'11:00:00'"),
        ),
    )

    for code, description, module in _NEW_PERMISSIONS:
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
                      'company.profile.read', 'company.profile.manage',
                      'facilities.manage', 'rates.manage'
                  )
                ON CONFLICT (tenant_id, role_id, permission_id) DO NOTHING;
            END LOOP;
        END
        $$
        """
    )
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute(
        "REVOKE UPDATE (legal_name, display_name, tax_identifier, billing_email, logo_url, "
        "brand_primary_color, brand_accent_color, updated_by_user_id, updated_at) "
        "ON companies FROM hotel_runtime"
    )
    op.execute("REVOKE DELETE ON property_facilities FROM hotel_runtime")
    op.execute("ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        DELETE FROM role_permissions
        WHERE permission_id IN (
            SELECT id FROM permissions
            WHERE code IN (
                'company.profile.read', 'company.profile.manage',
                'facilities.manage', 'rates.manage'
            )
        )
        """
    )
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute(
        "DELETE FROM permissions WHERE code IN "
        "('company.profile.read', 'company.profile.manage', 'facilities.manage', 'rates.manage')"
    )
    op.drop_column("properties", "check_out_time")
    op.drop_column("properties", "check_in_time")
    op.drop_constraint("ck_companies_brand_colors", "companies", type_="check")
    op.drop_column("companies", "brand_accent_color")
    op.drop_column("companies", "brand_primary_color")
    op.drop_column("companies", "logo_url")
