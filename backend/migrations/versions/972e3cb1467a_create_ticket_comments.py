"""Create ticket comments and internal notes.

Revision ID: 972e3cb1467a
Revises: c451419393d0
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "972e3cb1467a"
down_revision: str | Sequence[str] | None = "c451419393d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ticket_comments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("tickets.id"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "visibility",
            sa.Enum(
                "PUBLIC",
                "INTERNAL",
                name="ck_ticket_comments_visibility",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("content ~ '[^[:space:]]'", name="ck_ticket_comments_content"),
    )
    op.create_index(
        "ix_ticket_comments_ticket_created", "ticket_comments", ["ticket_id", "created_at", "id"]
    )


def downgrade() -> None:
    op.drop_table("ticket_comments")
