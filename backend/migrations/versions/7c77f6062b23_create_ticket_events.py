"""Create audit events for ticket changes.

Revision ID: 7c77f6062b23
Revises: 972e3cb1467a
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "7c77f6062b23"
down_revision: str | Sequence[str] | None = "972e3cb1467a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ticket_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "event_type",
            sa.Enum(
                "CREATED",
                "ASSIGNED",
                "REASSIGNED",
                "PRIORITY_CHANGED",
                "DIAGNOSIS_CHANGED",
                "STATUS_CHANGED",
                "RESOLVED",
                "REOPENED",
                native_enum=False,
                create_constraint=True,
                name="ck_ticket_events_type",
            ),
            nullable=False,
        ),
        sa.Column(
            "visibility",
            sa.Enum(
                "PUBLIC",
                "INTERNAL",
                native_enum=False,
                create_constraint=True,
                name="ck_ticket_events_visibility",
            ),
            nullable=False,
        ),
        sa.Column("previous_values", JSONB(none_as_null=True), nullable=True),
        sa.Column("new_values", JSONB(none_as_null=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_ticket_events_ticket_created", "ticket_events", ["ticket_id", "created_at", "id"]
    )


def downgrade() -> None:
    op.drop_table("ticket_events")
