"""Create categories and tickets.

Revision ID: c451419393d0
Revises: 60a9686789ba
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c451419393d0"
down_revision: str | Sequence[str] | None = "60a9686789ba"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
    )
    op.create_index(
        "uq_categories_name_lower", "categories", [sa.text("lower(name)")], unique=True
    )
    op.create_table(
        "tickets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "public_id",
            sa.String(20),
            sa.Computed(
                "'HD-' || lpad(id::text, greatest(6, length(id::text)), '0')",
                persisted=True,
            ),
            nullable=False,
            unique=True,
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("requester_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("assignee_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column(
            "priority",
            sa.Enum(
                "LOW", "MEDIUM", "HIGH", "CRITICAL",
                name="ck_tickets_priority", native_enum=False, create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "OPEN", "IN_PROGRESS", "WAITING_USER", "WAITING_THIRD_PARTY",
                "RESOLVED", "CLOSED",
                name="ck_tickets_status", native_enum=False, create_constraint=True,
            ),
            server_default="OPEN",
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("first_response_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("diagnosis", sa.Text()),
        sa.Column("solution", sa.Text()),
        sa.CheckConstraint(
            "status NOT IN ('RESOLVED', 'CLOSED') OR "
            "(resolved_at IS NOT NULL AND solution IS NOT NULL AND solution ~ '[^[:space:]]')",
            name="ck_tickets_resolution",
        ),
    )
    op.create_index("ix_tickets_assignee_id", "tickets", ["assignee_id"])
    op.create_index("ix_tickets_category_id", "tickets", ["category_id"])
    op.create_index("ix_tickets_requester_id", "tickets", ["requester_id"])


def downgrade() -> None:
    op.drop_table("tickets")
    op.drop_table("categories")
