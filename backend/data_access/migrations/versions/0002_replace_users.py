"""Replace the Telegram users table with sign-in users, and add one test user.

Existing questions and their results are kept: they are unlinked from the old
users (user_id becomes NULL) before that table is dropped, because the old
foreign key cascaded deletes.

Revision ID: 0002_replace_users
Revises: 0001_initial_schema
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from backend.core.security import hash_password

revision: str = "0002_replace_users"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_USER_FK = "user_questions_user_id_fkey"
NEW_USER_FK = "fk_user_questions_user_id_users"


def upgrade() -> None:
    # 1. Detach questions from the old users so dropping them deletes nothing else.
    op.drop_constraint(OLD_USER_FK, "user_questions", type_="foreignkey")
    op.alter_column("user_questions", "user_id", existing_type=sa.Integer(), nullable=True)
    op.execute("UPDATE user_questions SET user_id = NULL")

    # 2. Replace the table.
    op.drop_table("users")
    users = op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )

    # 3. Link questions to the new users; deleting a user keeps their questions.
    op.create_foreign_key(
        NEW_USER_FK, "user_questions", "users", ["user_id"], ["id"], ondelete="SET NULL"
    )

    # 4. Test user for development.
    op.bulk_insert(
        users,
        [
            {
                "username": "ohadhoud",
                "hashed_password": hash_password("koko1234"),
                "first_name": "عمر",
                "last_name": "أبو هدهود",
            }
        ],
    )


def downgrade() -> None:
    # The old Telegram identities are not restored; questions stay unlinked.
    op.drop_constraint(NEW_USER_FK, "user_questions", type_="foreignkey")
    op.drop_table("users")
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("external_user_id", sa.String(length=128), nullable=False),
        sa.Column("telegram_chat_id", sa.String(length=128), nullable=True),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column("first_name", sa.String(length=255), nullable=True),
        sa.Column("last_name", sa.String(length=255), nullable=True),
        sa.Column("language_code", sa.String(length=16), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source", "external_user_id", name="uq_users_source_external_user_id"),
    )
    op.create_foreign_key(OLD_USER_FK, "user_questions", "users", ["user_id"], ["id"], ondelete="CASCADE")
