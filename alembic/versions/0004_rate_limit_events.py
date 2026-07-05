"""add rate limit events

Revision ID: 0004_rate_limit_events
Revises: 0003_remove_result_feedback
Create Date: 2026-07-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_rate_limit_events"
down_revision: str | None = "0003_remove_result_feedback"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rate_limit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("route", sa.String(length=128), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_rate_limit_events_route_scope_key_created",
        "rate_limit_events",
        ["route", "scope", "key", "created_at"],
        unique=False,
    )
    op.create_index("ix_rate_limit_events_created_at", "rate_limit_events", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_rate_limit_events_created_at", table_name="rate_limit_events")
    op.drop_index("ix_rate_limit_events_route_scope_key_created", table_name="rate_limit_events")
    op.drop_table("rate_limit_events")
