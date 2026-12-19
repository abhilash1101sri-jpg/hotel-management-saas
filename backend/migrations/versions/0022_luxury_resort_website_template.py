"""Add a luxury resort website template."""

import json

import sqlalchemy as sa
from alembic import op

revision = "0022_luxury_resort_web"
down_revision = "0021_operational_staff_rls"
branch_labels = None
depends_on = None

_TEMPLATE_CODE = "luxury-resort"
_TEMPLATE_SCHEMA = {
    "layout": "resort",
    "sections": [
        "hero",
        "about",
        "rooms",
        "amenities",
        "gallery",
        "location",
        "contact",
        "booking",
    ],
}


def upgrade() -> None:
    op.execute("ALTER TABLE website_templates DISABLE ROW LEVEL SECURITY")
    op.get_bind().execute(
        sa.text(
            "INSERT INTO website_templates (code, version, name, schema, is_active) "
            "VALUES (:code, 1, :name, CAST(:schema AS jsonb), true) "
            "ON CONFLICT (code, version) DO NOTHING"
        ),
        {
            "code": _TEMPLATE_CODE,
            "name": "Luxury Resort",
            "schema": json.dumps(_TEMPLATE_SCHEMA),
        },
    )
    op.execute("ALTER TABLE website_templates ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE website_templates FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.execute("ALTER TABLE website_templates DISABLE ROW LEVEL SECURITY")
    op.get_bind().execute(
        sa.text("DELETE FROM website_templates WHERE code = :code AND version = 1"),
        {"code": _TEMPLATE_CODE},
    )
    op.execute("ALTER TABLE website_templates ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE website_templates FORCE ROW LEVEL SECURITY")
