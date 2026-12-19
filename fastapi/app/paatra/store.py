"""Session and profile store: one encrypted row per family, SQLite (hackathon), 60-day retention.

- The row key is a pseudonym (HMAC of the web session id or the phone number), never the raw value.
- Everything personal (profile, recent messages, phone number for WhatsApp replies) is in one
  Fernet-encrypted blob. The key lives only in .env.
- DELETE removes the row at once and keeps a PII-free tombstone (when consent was given / withdrawn).
- Rows untouched for `retention_days` are purged on startup and hourly.
- Voice notes and photos are never stored here (memory only).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet

from app.paatra.ops import now_ist
from app.paatra.settings import settings

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "paatra.db"
_lock = threading.Lock()
_fernet: Fernet | None = None


def _f() -> Fernet:
    global _fernet
    if _fernet is None:
        if not settings.paatra_data_key:
            raise RuntimeError("PAATRA_DATA_KEY missing in .env")
        _fernet = Fernet(settings.paatra_data_key.get_secret_value().encode())
    return _fernet


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA secure_delete=ON")  # overwrite deleted content on disk
    return c


def init() -> None:
    DB_PATH.parent.mkdir(exist_ok=True)
    with _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
              user_key TEXT PRIMARY KEY, channel TEXT NOT NULL, state TEXT NOT NULL,
              blob BLOB NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_sessions_updated ON sessions(updated_at);
            CREATE TABLE IF NOT EXISTS seen_messages (message_id TEXT PRIMARY KEY, at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS consent_log (
              user_key TEXT NOT NULL, event TEXT NOT NULL, notice_version TEXT NOT NULL, at TEXT NOT NULL);
            """
        )
    purge_expired()


def load(user_key: str) -> dict[str, Any] | None:
    with _conn() as c:
        row = c.execute("SELECT blob FROM sessions WHERE user_key=?", (user_key,)).fetchone()
    if not row:
        return None
    return json.loads(_f().decrypt(row[0]))


def save(user_key: str, channel: str, data: dict[str, Any]) -> None:
    blob = _f().encrypt(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    now = now_ist().isoformat()
    with _lock, _conn() as c:
        c.execute(
            """INSERT INTO sessions(user_key, channel, state, blob, created_at, updated_at)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(user_key) DO UPDATE SET state=excluded.state, blob=excluded.blob,
               updated_at=excluded.updated_at""",
            (user_key, channel, data.get("state", "AWAIT_CONSENT"), blob, now, now),
        )


def delete(user_key: str) -> bool:
    with _lock, _conn() as c:
        n = c.execute("DELETE FROM sessions WHERE user_key=?", (user_key,)).rowcount
        c.execute("INSERT INTO consent_log VALUES (?,?,?,?)", (user_key, "deleted", "v1", now_ist().isoformat()))
    return n > 0


def log_consent(user_key: str, event: str) -> None:
    with _conn() as c:
        c.execute("INSERT INTO consent_log VALUES (?,?,?,?)", (user_key, event, "v1", now_ist().isoformat()))


def seen_before(message_id: str) -> bool:
    """Idempotency for webhooks: True if this message id was already processed."""
    with _lock, _conn() as c:
        try:
            c.execute("INSERT INTO seen_messages VALUES (?,?)", (message_id, now_ist().isoformat()))
            return False
        except sqlite3.IntegrityError:
            return True


def purge_expired() -> int:
    cutoff = (now_ist() - timedelta(days=settings.retention_days)).isoformat()
    with _lock, _conn() as c:
        n = c.execute("DELETE FROM sessions WHERE updated_at < ?", (cutoff,)).rowcount
        c.execute("DELETE FROM seen_messages WHERE at < ?", ((now_ist() - timedelta(days=2)).isoformat(),))
    return n
