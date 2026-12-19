"""paatra store: sessions, seen_messages, consent_log

The same tables store.init() creates. Each one is created only if missing, so this migration is safe on a
database where the app already started once (it creates them too), and on an empty one.

Revision ID: 7c41d2a9e8f3
Revises: e504c3216a87
Create Date: 2026-12-19 17:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "7c41d2a9e8f3"
down_revision: Union[str, Sequence[str], None] = "e504c3216a87"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "sessions" not in existing:
        op.create_table(
            "sessions",
            sa.Column("user_key", sa.Text(), nullable=False),
            sa.Column("channel", sa.Text(), nullable=False),
            sa.Column("state", sa.Text(), nullable=False),
            sa.Column("blob", sa.LargeBinary(), nullable=False),
            sa.Column("created_at", sa.Text(), nullable=False),
            sa.Column("updated_at", sa.Text(), nullable=False),
            sa.PrimaryKeyConstraint("user_key"),
        )
        op.create_index("idx_sessions_updated", "sessions", ["updated_at"], unique=False)
    if "seen_messages" not in existing:
        op.create_table(
            "seen_messages",
            sa.Column("message_id", sa.Text(), nullable=False),
            sa.Column("at", sa.Text(), nullable=False),
            sa.PrimaryKeyConstraint("message_id"),
        )
    if "consent_log" not in existing:
        op.create_table(
            "consent_log",
            sa.Column("user_key", sa.Text(), nullable=False),
            sa.Column("event", sa.Text(), nullable=False),
            sa.Column("notice_version", sa.Text(), nullable=False),
            sa.Column("at", sa.Text(), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("consent_log")
    op.drop_table("seen_messages")
    op.drop_index("idx_sessions_updated", table_name="sessions")
    op.drop_table("sessions")
