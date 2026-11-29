"""Tests for backend/models/migrations.py and the init_db() startup step.

The "old" databases below are built from the original MVP schema, the way a
teammate's existing smartrecall.db would look before this feature work.
"""

import sqlite3
from pathlib import Path

import pytest

from backend.app import init_db
from backend.models import card, deck, migrations

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SCHEMA_PATH = _PROJECT_ROOT / "database" / "schema.sql"

_V0_SCHEMA = """
CREATE TABLE decks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deck_id INTEGER NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    difficulty TEXT DEFAULT 'medium',
    next_review_date TIMESTAMP,
    FOREIGN KEY (deck_id) REFERENCES decks(id)
);
"""


def _make_old_db(path, extra_sql=""):
    """Create a database with the original schema and one saved card."""
    conn = sqlite3.connect(path)
    conn.executescript(_V0_SCHEMA + extra_sql)
    conn.execute("INSERT INTO decks (name) VALUES ('Old deck')")
    conn.execute(
        "INSERT INTO cards (deck_id, question, answer, difficulty, next_review_date) "
        "VALUES (1, 'Old question', 'Old answer', 'hard', '2026-11-01')"
    )
    conn.commit()
    conn.close()


def _columns(path, table):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(f"PRAGMA table_info({table})").fetchall()
    finally:
        conn.close()


def _version(path):
    conn = sqlite3.connect(path)
    try:
        return migrations.get_schema_version(conn)
    finally:
        conn.close()


def _migrate(path):
    conn = sqlite3.connect(path)
    try:
        migrations.migrate_database(conn)
    finally:
        conn.close()


def test_new_schema_file_is_at_the_latest_version(tmp_path):
    path = tmp_path / "fresh.db"
    conn = sqlite3.connect(path)
    conn.executescript(_SCHEMA_PATH.read_text())
    conn.close()

    assert _version(path) == migrations.LATEST_SCHEMA_VERSION


def test_migrating_an_old_database_keeps_existing_data(tmp_path):
    path = tmp_path / "old.db"
    _make_old_db(path)

    _migrate(path)

    conn = sqlite3.connect(path)
    row = conn.execute(
        "SELECT question, answer, difficulty, next_review_date, question_type, options "
        "FROM cards"
    ).fetchone()
    conn.close()
    assert row == ("Old question", "Old answer", "hard", "2026-11-01", "flashcard", None)
    assert _version(path) == migrations.LATEST_SCHEMA_VERSION


def test_migrated_database_matches_the_schema_file(tmp_path):
    fresh = tmp_path / "fresh.db"
    conn = sqlite3.connect(fresh)
    conn.executescript(_SCHEMA_PATH.read_text())
    conn.close()
    old = tmp_path / "old.db"
    _make_old_db(old)

    _migrate(old)

    for table in ("decks", "cards", "study_log"):
        assert _columns(old, table) == _columns(fresh, table)


def test_migrating_twice_changes_nothing(tmp_path):
    path = tmp_path / "old.db"
    _make_old_db(path)
    _migrate(path)
    before = _columns(path, "cards")

    _migrate(path)

    assert _columns(path, "cards") == before
    assert _version(path) == migrations.LATEST_SCHEMA_VERSION


def test_migration_resumes_after_an_interrupted_step(tmp_path):
    path = tmp_path / "half.db"
    _make_old_db(path)
    conn = sqlite3.connect(path)
    conn.execute("ALTER TABLE cards ADD COLUMN question_type TEXT NOT NULL DEFAULT 'flashcard'")
    conn.commit()
    conn.close()

    _migrate(path)

    assert [c[1] for c in _columns(path, "cards")][-2:] == ["question_type", "options"]
    assert _version(path) == migrations.LATEST_SCHEMA_VERSION


def test_migrating_a_version_one_database_adds_only_the_study_log(tmp_path):
    path = tmp_path / "v1.db"
    _make_old_db(path)
    conn = sqlite3.connect(path)
    conn.execute("ALTER TABLE cards ADD COLUMN question_type TEXT NOT NULL DEFAULT 'flashcard'")
    conn.execute("ALTER TABLE cards ADD COLUMN options TEXT")
    conn.execute("PRAGMA user_version = 1")
    conn.commit()
    conn.close()

    _migrate(path)

    assert _columns(path, "study_log")
    assert _version(path) == migrations.LATEST_SCHEMA_VERSION


def test_database_newer_than_the_app_is_refused(tmp_path):
    path = tmp_path / "future.db"
    _make_old_db(path)
    conn = sqlite3.connect(path)
    conn.execute(f"PRAGMA user_version = {migrations.LATEST_SCHEMA_VERSION + 1}")
    conn.commit()
    conn.close()

    with pytest.raises(RuntimeError, match="newer than this app"):
        _migrate(path)


def test_migrating_a_database_without_a_cards_table_raises_runtime_error(tmp_path):
    path = tmp_path / "broken.db"
    sqlite3.connect(path).close()

    with pytest.raises(RuntimeError, match="Could not update the database schema"):
        _migrate(path)


def test_init_db_upgrades_an_old_database_and_models_then_work(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    _make_old_db(path)
    monkeypatch.setenv("DATABASE_PATH", str(path))

    init_db()

    saved = card.get_cards(1)[0]
    assert saved["question"] == "Old question"
    assert saved["question_type"] == "flashcard"
    card.save_cards(
        1,
        [{"question": "TF", "answer": "true", "question_type": "true_false"}],
    )
    assert len(card.get_cards(1)) == 2
    assert [d["card_count"] for d in deck.list_decks()] == [2]


def test_init_db_creates_a_new_database_at_the_latest_version(tmp_path, monkeypatch):
    path = tmp_path / "data" / "brand_new.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))

    init_db()
    init_db()  # a second start must not fail or change anything

    assert _version(path) == migrations.LATEST_SCHEMA_VERSION
    assert _columns(path, "study_log")
