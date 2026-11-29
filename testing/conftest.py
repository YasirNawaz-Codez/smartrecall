"""Shared pytest fixtures for the tests added after the MVP.

test_models.py and test_routes.py define their own copies of ``db_path``,
``empty_db``, ``unopenable_db`` and ``client``. A fixture defined in a test
file takes precedence over this file, so those older tests are unaffected.
Every fixture here works on a temporary database in tmp_path; the real
database/smartrecall.db is never used.
"""

import sqlite3
from pathlib import Path

import pytest

from backend.app import create_app

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SCHEMA_PATH = _PROJECT_ROOT / "database" / "schema.sql"
_REAL_DB_PATH = _PROJECT_ROOT / "database" / "smartrecall.db"


def _real_db_state():
    """Return (exists, mtime) for the real database file."""
    if not _REAL_DB_PATH.exists():
        return (False, None)
    return (True, _REAL_DB_PATH.stat().st_mtime_ns)


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    """Point the models at a fresh temporary database with the real schema."""
    real_db_before = _real_db_state()

    path = tmp_path / "test.db"
    conn = sqlite3.connect(path)
    conn.executescript(_SCHEMA_PATH.read_text())
    conn.close()
    monkeypatch.setenv("DATABASE_PATH", str(path))

    yield path

    assert _real_db_state() == real_db_before, "Test touched the real database file"


@pytest.fixture
def empty_db(tmp_path, monkeypatch):
    """Point the models at a valid SQLite file that has no tables."""
    path = tmp_path / "empty.db"
    sqlite3.connect(path).close()
    monkeypatch.setenv("DATABASE_PATH", str(path))
    return path


@pytest.fixture
def unopenable_db(tmp_path, monkeypatch):
    """Point the models at a path whose parent folder does not exist."""
    path = tmp_path / "missing_folder" / "test.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    return path


@pytest.fixture
def client(db_path, monkeypatch):
    """Flask test client on a temporary database, with no Gemini API key."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def query_rows(path, sql, params=()):
    """Run a read-only query against a database file and return all rows."""
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()
