"""Allow runtime inserts of the user verification timestamp."""

from alembic import op

revision = "0016_user_verified_insert"
down_revision = "0015_owner_first_login_password"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("GRANT INSERT (email_verified_at) ON users TO hotel_runtime")


def downgrade() -> None:
    op.execute("REVOKE INSERT (email_verified_at) ON users FROM hotel_runtime")
