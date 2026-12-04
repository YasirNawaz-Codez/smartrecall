"""Schema versioning: brings an existing SmartRecall database up to date.

database/schema.sql always describes the *latest* schema, so a brand-new
database is created at the latest version directly. A database created by an
older version of the app is upgraded here, one step at a time, using SQLite's
built-in ``PRAGMA user_version`` as the schema version number.

Versions:
    0  original MVP schema (decks and cards only)
    1  cards.question_type and cards.options (quiz modes)
    2  study_log table (progress dashboard)

Every step is safe to run twice, so a step that was interrupted before the
version number was saved can simply be run again.
"""

import sqlite3
from typing import Callable


def get_schema_version(conn: sqlite3.Connection) -> int:
    """Return the schema version stored in the database (0 if never set)."""
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def _migrate_to_v1(conn: sqlite3.Connection) -> None:
    """Add the quiz columns to cards."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(cards)")}
    if not existing:
        raise sqlite3.OperationalError("table cards does not exist")
    if "question_type" not in existing:
        conn.execute(
            "ALTER TABLE cards "
            "ADD COLUMN question_type TEXT NOT NULL DEFAULT 'flashcard'"
        )
    if "options" not in existing:
        conn.execute("ALTER TABLE cards ADD COLUMN options TEXT")


def _migrate_to_v2(conn: sqlite3.Connection) -> None:
    """Create the study_log table used by the progress dashboard."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS study_log ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "card_id INTEGER NOT NULL, "
        "activity TEXT NOT NULL CHECK (activity IN ('review', 'quiz')), "
        "correct INTEGER, "
        "rating TEXT, "
        "studied_at TIMESTAMP NOT NULL, "
        "FOREIGN KEY (card_id) REFERENCES cards(id))"
    )


# Index 0 upgrades version 0 -> 1, index 1 upgrades 1 -> 2, and so on.
_MIGRATIONS: tuple[Callable[[sqlite3.Connection], None], ...] = (
    _migrate_to_v1,
    _migrate_to_v2,
)

LATEST_SCHEMA_VERSION = len(_MIGRATIONS)


def migrate_database(conn: sqlite3.Connection) -> None:
    """Upgrade the database behind ``conn`` to LATEST_SCHEMA_VERSION.

    Does nothing if the database is already up to date. Existing rows are
    kept: new columns get their default values.

    Raises:
        RuntimeError: If the database is newer than this version of the app,
            or an upgrade step fails.
    """
    try:
        version = get_schema_version(conn)
        if version > LATEST_SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {version} is newer than this app "
                f"supports ({LATEST_SCHEMA_VERSION}). Update the app."
            )
        for target, step in enumerate(_MIGRATIONS, start=1):
            if version < target:
                step(conn)
                # target is an int from enumerate, never user input.
                conn.execute(f"PRAGMA user_version = {target}")
        conn.commit()
    except sqlite3.Error as exc:
        raise RuntimeError(f"Could not update the database schema: {exc}") from exc
