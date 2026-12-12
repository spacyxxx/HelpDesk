"""Store first response and resolution deadlines for all tickets.

Revision ID: 7e6c798c5d44
Revises: 7c77f6062b23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "7e6c798c5d44"
down_revision: str | Sequence[str] | None = "7c77f6062b23"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Add both stored columns together so PostgreSQL rewrites existing rows once.
    op.execute(
        """
        ALTER TABLE tickets
        ADD COLUMN first_response_due_at timestamptz GENERATED ALWAYS AS (
            timezone('UTC', timezone('UTC', created_at) + make_interval(mins =>
                CASE priority
                    WHEN 'CRITICAL' THEN 15
                    WHEN 'HIGH' THEN 60
                    WHEN 'MEDIUM' THEN 240
                    WHEN 'LOW' THEN 480
                    ELSE 0
                END))
        ) STORED NOT NULL,
        ADD COLUMN resolution_due_at timestamptz GENERATED ALWAYS AS (
            timezone('UTC', timezone('UTC', created_at) + make_interval(mins =>
                CASE priority
                    WHEN 'CRITICAL' THEN 240
                    WHEN 'HIGH' THEN 480
                    WHEN 'MEDIUM' THEN 1440
                    WHEN 'LOW' THEN 2880
                    ELSE 0
                END))
        ) STORED NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_column("tickets", "resolution_due_at")
    op.drop_column("tickets", "first_response_due_at")
