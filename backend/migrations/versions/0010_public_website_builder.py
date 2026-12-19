"""Add tenant-scoped public website editing, assets, and contact submissions."""

import json

import sqlalchemy as sa
from alembic import op

revision = "0010_public_website_builder"
down_revision = "0009_company_admin_module"
branch_labels = None
depends_on = None

_TEMPLATE_SCHEMA = {
    "layout": "classic",
    "sections": ["hero", "about", "rooms", "facilities", "gallery", "location", "contact"],
    "contentSchema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["heroTitle"],
        "properties": {
            "heroTitle": {"type": "string", "maxLength": 120},
            "heroSubtitle": {"type": "string", "maxLength": 240},
            "aboutHtml": {"type": "string", "maxLength": 12000},
            "contactEmail": {"type": ["string", "null"], "maxLength": 320},
            "contactPhone": {"type": ["string", "null"], "maxLength": 40},
            "contactAddress": {"type": ["string", "null"], "maxLength": 500},
            "logoAssetId": {"type": ["string", "null"], "format": "uuid"},
            "bannerAssetId": {"type": ["string", "null"], "format": "uuid"},
            "gallery": {
                "type": "array",
                "maxItems": 20,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["assetId", "altText"],
                    "properties": {
                        "assetId": {"type": "string", "format": "uuid"},
                        "altText": {"type": "string", "maxLength": 250},
                    },
                },
            },
        },
    },
}

_PUBLIC_ACTIVE_TENANT_POLICY = "status = 'active'"


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_tenant_websites_tenant_id",
        "tenant_websites",
        ["tenant_id"],
    )
    op.create_table(
        "website_assets",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("website_id", sa.Uuid(), nullable=False),
        sa.Column("blob_key", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("original_filename", sa.Text(), nullable=False),
        sa.Column("byte_length", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.Column("created_by_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "website_id"],
            ["tenant_websites.tenant_id", "tenant_websites.id"],
            name="fk_website_assets_website",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "tenant_id", "website_id", "id", name="uq_website_assets_website_id"
        ),
        sa.CheckConstraint("kind IN ('logo', 'banner', 'gallery')", name="ck_website_assets_kind"),
        sa.CheckConstraint("byte_length > 0", name="ck_website_assets_byte_length"),
    )
    op.create_index(
        "ix_website_assets_website",
        "website_assets",
        ["tenant_id", "website_id"],
    )
    op.create_table(
        "website_contact_submissions",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("website_id", sa.Uuid(), nullable=False),
        sa.Column("sender_name", sa.String(200), nullable=False),
        sa.Column("sender_email", sa.String(320), nullable=False),
        sa.Column("subject", sa.String(200)),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("transaction_timestamp()"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "website_id"],
            ["tenant_websites.tenant_id", "tenant_websites.id"],
            name="fk_website_contact_submissions_website",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("length(sender_name) > 0", name="ck_website_contact_sender_name"),
        sa.CheckConstraint("length(message) > 0", name="ck_website_contact_message"),
    )
    op.create_index(
        "ix_website_contact_submissions_website_submitted",
        "website_contact_submissions",
        ["tenant_id", "website_id", "submitted_at"],
    )

    for table_name in ("website_assets", "website_contact_submissions"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table_name} "
            "USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)"
        )
    op.execute(
        "GRANT SELECT, INSERT ON website_assets, website_contact_submissions TO hotel_runtime"
    )
    op.execute(
        "GRANT SELECT ON website_assets, website_contact_submissions TO hotel_runtime"
    )
    op.execute("REVOKE UPDATE, DELETE ON website_assets FROM hotel_runtime")
    op.execute("REVOKE UPDATE, DELETE ON website_contact_submissions FROM hotel_runtime")

    op.execute(
        "CREATE POLICY tenant_public_active_lookup ON tenants "
        f"FOR SELECT USING ({_PUBLIC_ACTIVE_TENANT_POLICY})"
    )

    op.get_bind().execute(
        sa.text(
            "INSERT INTO website_templates (code, version, name, schema, is_active) "
            "VALUES (:code, 1, :name, CAST(:schema AS jsonb), true) "
            "ON CONFLICT (code, version) DO NOTHING"
        ),
        {
            "code": "classic-hotel",
            "name": "Classic Hotel",
            "schema": json.dumps(_TEMPLATE_SCHEMA),
        },
    )
    op.execute(
        "INSERT INTO permissions (code, description, module) "
        "VALUES ('website.contacts.read', 'Read public website contact submissions', 'websites') "
        "ON CONFLICT (code) DO NOTHING"
    )
    op.execute("ALTER TABLE roles NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY")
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
                  AND permissions.code IN ('websites.manage', 'website.contacts.read')
                ON CONFLICT (tenant_id, role_id, permission_id) DO NOTHING;
            END LOOP;
        END
        $$
        """
    )
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute("ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE code = 'website.contacts.read')"
    )
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE roles FORCE ROW LEVEL SECURITY")
    op.execute("DELETE FROM permissions WHERE code = 'website.contacts.read'")
    op.execute("DROP POLICY tenant_public_active_lookup ON tenants")
    for table_name in ("website_contact_submissions", "website_assets"):
        op.execute(f"REVOKE SELECT, INSERT ON {table_name} FROM hotel_runtime")
        op.execute(f"DROP POLICY tenant_isolation ON {table_name}")
        op.execute(f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY")
        op.drop_table(table_name)
    op.drop_constraint("uq_tenant_websites_tenant_id", "tenant_websites", type_="unique")
