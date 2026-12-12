"""Store internal ticket notifications per recipient."""

import sqlalchemy as sa
from alembic import op

revision = "47a065f1c8ed"
down_revision = "7e6c798c5d44"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id"), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "CREATED", "ASSIGNED", "REASSIGNED", "STATUS_CHANGED", "RESOLVED",
                "REOPENED", "COMMENT", "RESPONSE_AT_RISK", "RESPONSE_BREACHED",
                "RESOLUTION_AT_RISK", "RESOLUTION_BREACHED",
                name="ck_notifications_kind", native_enum=False, create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(), nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "recipient_id", "ticket_id", "kind", "source_id", name="uq_notifications_source"
        ),
    )
    op.create_index(
        "ix_notifications_recipient_created", "notifications",
        ["recipient_id", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_table("notifications")
