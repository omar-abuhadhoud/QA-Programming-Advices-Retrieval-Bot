"""Keep the original video moments with each saved answer."""

import sqlalchemy as sa
from alembic import op

revision = "0011_chat_sources"
down_revision = "0010_drop_unused_tables"


def upgrade() -> None:
    op.add_column("chat_turns", sa.Column("sources", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("chat_turns", "sources")
