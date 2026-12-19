"""Allow runtime password updates to maintain the user timestamp."""

from alembic import op

revision = "0017_user_updated_at"
down_revision = "0016_user_verified_insert"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "GRANT UPDATE (password_hash, must_change_password, updated_at) "
        "ON users TO hotel_runtime"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE UPDATE (updated_at) ON users FROM hotel_runtime"
    )
