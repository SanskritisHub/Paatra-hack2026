"""Paatra's tables: the same three tables on PostgreSQL (Docker) and SQLite.

Times are ISO 8601 text in IST (ops.now_ist), as before: the retention purge compares them as strings.
Everything personal is inside sessions.blob (Fernet-encrypted JSON); see app/paatra/store.py.
"""

from sqlalchemy import Column, Index, LargeBinary, Table, Text

from app.core.database import Base

sessions = Table(
    "sessions",
    Base.metadata,
    Column("user_key", Text, primary_key=True),  # "web:<hmac>" or "wa:<hmac>", never a raw id
    Column("channel", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("blob", LargeBinary, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
    Index("idx_sessions_updated", "updated_at"),
)

seen_messages = Table(
    "seen_messages",
    Base.metadata,
    Column("message_id", Text, primary_key=True),  # Twilio MessageSid
    Column("at", Text, nullable=False),
)

consent_log = Table(
    "consent_log",
    Base.metadata,
    Column("user_key", Text, nullable=False),
    Column("event", Text, nullable=False),
    Column("notice_version", Text, nullable=False),
    Column("at", Text, nullable=False),
)

PAATRA_TABLES = [sessions, seen_messages, consent_log]
