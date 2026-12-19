"""The store on both databases it runs on: SQLite always, PostgreSQL when TEST_POSTGRES_URL is set, e.g.
postgresql+psycopg://starter:<DB_PASSWORD>@localhost:5432/starter after `docker compose up -d db`.
PostgreSQL runs inside a throwaway schema that is dropped afterwards, so real rows are never touched.
"""

import os
import uuid
from datetime import timedelta

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, select, text

from app.core import database
from app.models.paatra import consent_log, seen_messages, sessions
from app.paatra import store
from app.paatra.ops import now_ist


@pytest.fixture(params=["sqlite", "postgresql"])
def engine(request, monkeypatch, tmp_path):
    admin, schema = None, None
    if request.param == "sqlite":
        eng = create_engine("sqlite:///" + (tmp_path / "store.db").as_posix())
    else:
        url = os.environ.get("TEST_POSTGRES_URL")
        if not url:
            pytest.skip("set TEST_POSTGRES_URL to run the store tests on PostgreSQL")
        schema = "test_" + uuid.uuid4().hex[:12]
        admin = create_engine(url)
        with admin.begin() as c:
            c.execute(text(f'CREATE SCHEMA "{schema}"'))
        eng = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    monkeypatch.setattr(database, "engine", eng)
    monkeypatch.setattr(store, "_fernet", Fernet(Fernet.generate_key()))
    store.init()
    store.init()  # twice: creating the tables is a no-op once they exist
    yield eng
    eng.dispose()
    if admin:
        with admin.begin() as c:
            c.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


def test_save_load_and_update(engine):
    store.save("web:a", "web", {"state": "AWAIT_CONSENT", "note": "नमस्ते"})
    with engine.connect() as c:
        created = c.execute(select(sessions.c.created_at)).scalar_one()
    store.save("web:a", "web", {"state": "PROFILING", "note": "दूसरा"})
    assert store.load("web:a") == {"state": "PROFILING", "note": "दूसरा"}
    with engine.connect() as c:
        row = c.execute(select(sessions.c.state, sessions.c.created_at, sessions.c.blob)).one()
    assert row.state == "PROFILING"
    assert row.created_at == created  # an update never moves created_at
    assert b"PROFILING" not in bytes(row.blob)  # encrypted at rest
    assert store.load("web:missing") is None


def test_delete_removes_the_row_and_logs_a_tombstone(engine):
    store.save("wa:b", "whatsapp", {"state": "PROFILING", "phone": "whatsapp:+919000000000"})
    store.log_consent("wa:b", "given")
    assert store.delete("wa:b") is True
    assert store.load("wa:b") is None
    assert store.delete("wa:b") is False
    with engine.connect() as c:
        events = c.execute(select(consent_log.c.event).where(consent_log.c.user_key == "wa:b")).scalars().all()
    assert sorted(events) == ["deleted", "deleted", "given"]


def test_seen_before_marks_each_message_once(engine):
    assert store.seen_before("SM1") is False
    assert store.seen_before("SM1") is True
    assert store.seen_before("SM2") is False


def test_purge_removes_only_expired_rows(engine):
    store.save("web:old", "web", {"state": "RESULTS"})
    store.save("web:new", "web", {"state": "RESULTS"})
    store.seen_before("SMold")
    with engine.begin() as c:
        c.execute(sessions.update().where(sessions.c.user_key == "web:old")
                  .values(updated_at=(now_ist() - timedelta(days=61)).isoformat()))
        c.execute(seen_messages.update().values(at=(now_ist() - timedelta(days=3)).isoformat()))
    assert store.purge_expired() == 1
    assert store.load("web:old") is None
    assert store.load("web:new") is not None
    assert store.seen_before("SMold") is False  # forgotten after 2 days
