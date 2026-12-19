"""Session and profile store: one encrypted row per family, 60-day retention.

The database is DATABASE_URL: PostgreSQL in Docker (docker compose up -d db), or a SQLite file.
Tables are defined in app/models/paatra.py and migrated by Alembic; init() also creates them if missing.

- The row key is a pseudonym (HMAC of the web session id or the phone number), never the raw value.
- Everything personal (profile, recent messages, phone number for WhatsApp replies) is in one
  Fernet-encrypted blob. The key lives only in .env.
- DELETE removes the row at once and keeps a PII-free tombstone (when consent was given / withdrawn).
- Rows untouched for `retention_days` are purged on startup and hourly.
- Voice notes and photos are never stored here (memory only).
"""

from __future__ import annotations

import contextlib
import json
import threading
from datetime import timedelta
from typing import Any

from cryptography.fernet import Fernet
from sqlalchemy import delete as sql_delete
from sqlalchemy import insert, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import Engine

from app.core import database
from app.models.paatra import PAATRA_TABLES, consent_log, seen_messages, sessions
from app.paatra.ops import now_ist
from app.paatra.settings import settings

_lock = threading.Lock()  # SQLite allows one writer at a time; PostgreSQL needs no lock
_fernet: Fernet | None = None


def _engine() -> Engine:
    return database.engine


def _write_lock() -> contextlib.AbstractContextManager:
    return _lock if _engine().dialect.name == "sqlite" else contextlib.nullcontext()


def _upsert_insert(table):
    """INSERT that supports ON CONFLICT, for the two databases we run on."""
    name = _engine().dialect.name
    if name == "postgresql":
        return postgresql.insert(table)
    if name == "sqlite":
        return sqlite.insert(table)
    raise RuntimeError(f"Paatra store supports PostgreSQL and SQLite, not {name}")


def _f() -> Fernet:
    global _fernet
    if _fernet is None:
        if not settings.paatra_data_key:
            raise RuntimeError("PAATRA_DATA_KEY missing in .env")
        _fernet = Fernet(settings.paatra_data_key.get_secret_value().encode())
    return _fernet


def init() -> None:
    database.Base.metadata.create_all(_engine(), tables=PAATRA_TABLES)  # no-op once Alembic has run
    purge_expired()


def load(user_key: str) -> dict[str, Any] | None:
    with _engine().connect() as c:
        blob = c.execute(select(sessions.c.blob).where(sessions.c.user_key == user_key)).scalar_one_or_none()
    if blob is None:
        return None
    return json.loads(_f().decrypt(bytes(blob)))


def save(user_key: str, channel: str, data: dict[str, Any]) -> None:
    blob = _f().encrypt(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    now = now_ist().isoformat()
    stmt = _upsert_insert(sessions).values(user_key=user_key, channel=channel,
                                           state=data.get("state", "AWAIT_CONSENT"),
                                           blob=blob, created_at=now, updated_at=now)
    stmt = stmt.on_conflict_do_update(
        index_elements=[sessions.c.user_key],
        set_={"state": stmt.excluded.state, "blob": stmt.excluded.blob, "updated_at": stmt.excluded.updated_at},
    )
    with _write_lock(), _engine().begin() as c:
        c.execute(stmt)


def delete(user_key: str) -> bool:
    with _write_lock(), _engine().begin() as c:
        n = c.execute(sql_delete(sessions).where(sessions.c.user_key == user_key)).rowcount
        c.execute(insert(consent_log).values(user_key=user_key, event="deleted", notice_version="v1",
                                             at=now_ist().isoformat()))
    return n > 0


def log_consent(user_key: str, event: str) -> None:
    with _write_lock(), _engine().begin() as c:
        c.execute(insert(consent_log).values(user_key=user_key, event=event, notice_version="v1",
                                             at=now_ist().isoformat()))


def seen_before(message_id: str) -> bool:
    """Idempotency for webhooks: True if this message id was already processed.

    RETURNING gives a row only when the insert happened (rowcount isn't reliable for INSERT on PostgreSQL).
    """
    stmt = _upsert_insert(seen_messages).values(message_id=message_id, at=now_ist().isoformat())
    stmt = stmt.on_conflict_do_nothing(index_elements=[seen_messages.c.message_id])
    with _write_lock(), _engine().begin() as c:
        return c.execute(stmt.returning(seen_messages.c.message_id)).first() is None


def purge_expired() -> int:
    cutoff = (now_ist() - timedelta(days=settings.retention_days)).isoformat()
    seen_cutoff = (now_ist() - timedelta(days=2)).isoformat()
    with _write_lock(), _engine().begin() as c:
        n = c.execute(sql_delete(sessions).where(sessions.c.updated_at < cutoff)).rowcount
        c.execute(sql_delete(seen_messages).where(seen_messages.c.at < seen_cutoff))
    return n
