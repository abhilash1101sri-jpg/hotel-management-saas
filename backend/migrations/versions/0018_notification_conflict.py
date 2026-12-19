"""Grant runtime SELECT on notification idempotency conflict columns."""

from alembic import op

revision = "0018_notification_conflict"
down_revision = "0017_user_updated_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "GRANT SELECT (tenant_id, idempotency_key) "
        "ON notification_outbox TO hotel_runtime"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE SELECT (tenant_id, idempotency_key) "
        "ON notification_outbox FROM hotel_runtime"
    )
