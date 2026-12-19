"""Require new company owners to change their temporary password."""

import sqlalchemy as sa
from alembic import op

revision = "0015_owner_first_login_password"
down_revision = "0014_reporting_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.execute(
        "GRANT INSERT (id, normalized_email, display_name, password_hash, must_change_password) "
        "ON users TO hotel_runtime"
    )
    op.execute("GRANT UPDATE (password_hash, must_change_password) ON users TO hotel_runtime")


def downgrade() -> None:
    op.execute(
        "REVOKE INSERT (id, normalized_email, display_name, password_hash, must_change_password) "
        "ON users FROM hotel_runtime"
    )
    op.execute("REVOKE UPDATE (password_hash, must_change_password) ON users FROM hotel_runtime")
    op.execute("GRANT UPDATE (password_hash) ON users TO hotel_runtime")
    op.drop_column("users", "must_change_password")
