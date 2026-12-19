"""Tests never touch a real database: not the Docker PostgreSQL in .env, not a local file.

DATABASE_URL is pointed at a throwaway SQLite file before any app module is imported (an environment
variable wins over .env). Set TEST_POSTGRES_URL to also run tests/test_paatra_store.py on PostgreSQL.
"""

import os
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.TemporaryDirectory(prefix="paatra-tests-", ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_tmp.name) / "test.db").as_posix()


@pytest.fixture(autouse=True, scope="session")
def _paatra_tables():
    """The interview tests write consent events, so the store's tables must exist."""
    from app.core import database
    from app.paatra import store

    store.init()
    yield
    database.engine.dispose()  # release the SQLite file, so Windows can delete the temp folder
