"""Study log model: all database access for the ``study_log`` table.

Every spaced-repetition rating and every scored quiz answer is recorded
here with a timestamp, so the progress dashboard can total them up.
"""

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from backend.models.card import RATINGS

_DEFAULT_DB_PATH = (
    Path(__file__).resolve().parents[2] / "database" / "smartrecall.db"
)


def _get_connection() -> sqlite3.Connection:
    """Open a SQLite connection with row access by column name.

    The database path comes from the DATABASE_PATH environment variable
    if set (used by tests), otherwise database/smartrecall.db.

    Raises:
        RuntimeError: If the database cannot be opened.
    """
    db_path = os.environ.get("DATABASE_PATH", str(_DEFAULT_DB_PATH))
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
    except sqlite3.Error as exc:
        raise RuntimeError(f"Could not open database at {db_path}: {exc}") from exc
    return conn


def _require_card_id(card_id: object) -> None:
    """Raise ValueError unless card_id is a plain integer."""
    if not isinstance(card_id, int) or isinstance(card_id, bool):
        raise ValueError("card_id must be an integer.")


def _timestamp(studied_at: Optional[str]) -> str:
    """Return studied_at as an ISO "YYYY-MM-DDTHH:MM:SS" string (now if None).

    Raises:
        ValueError: If studied_at is given but is not an ISO date-time.
    """
    if studied_at is None:
        return datetime.now().isoformat(timespec="seconds")
    try:
        return datetime.fromisoformat(studied_at).isoformat(timespec="seconds")
    except (TypeError, ValueError) as exc:
        raise ValueError("studied_at must be an ISO date-time string.") from exc


def _insert_rows(rows: list[tuple]) -> None:
    """Insert (card_id, activity, correct, rating, studied_at) rows in one transaction."""
    conn = _get_connection()
    try:
        with conn:
            conn.executemany(
                "INSERT INTO study_log (card_id, activity, correct, rating, studied_at) "
                "VALUES (?, ?, ?, ?, ?)",
                rows,
            )
    except sqlite3.IntegrityError as exc:
        raise RuntimeError(
            f"Could not log study activity; the card may not exist: {exc}"
        ) from exc
    except sqlite3.Error as exc:
        raise RuntimeError(f"Failed to log study activity: {exc}") from exc
    finally:
        conn.close()


def log_review(card_id: int, rating: str, studied_at: Optional[str] = None) -> None:
    """Record that a card was reviewed and rated easy, medium or hard.

    Raises:
        ValueError: If card_id, rating or studied_at is invalid.
        RuntimeError: If the card does not exist or the database fails.
    """
    _require_card_id(card_id)
    if rating not in RATINGS:
        raise ValueError(f"rating must be one of {', '.join(RATINGS)}.")
    _insert_rows([(card_id, "review", None, rating, _timestamp(studied_at))])


def log_quiz_answers(
    results: list[tuple[int, bool]], studied_at: Optional[str] = None
) -> None:
    """Record scored quiz answers, one (card_id, was_correct) pair per question.

    All answers are saved in one transaction. An empty list does nothing.

    Raises:
        ValueError: If results or studied_at is invalid.
        RuntimeError: If a card does not exist or the database fails.
    """
    if not isinstance(results, list):
        raise ValueError("results must be a list of (card_id, correct) pairs.")
    if not results:
        return
    stamp = _timestamp(studied_at)
    rows = []
    for card_id, correct in results:
        _require_card_id(card_id)
        if not isinstance(correct, bool):
            raise ValueError("correct must be True or False.")
        rows.append((card_id, "quiz", int(correct), None, stamp))
    _insert_rows(rows)


def get_totals() -> dict:
    """Return overall study totals.

    The dict has: cards_studied (distinct cards with any activity),
    reviews (ratings given), quiz_answered, quiz_correct.

    Raises:
        RuntimeError: If the database operation fails.
    """
    conn = _get_connection()
    try:
        row = conn.execute(
            "SELECT COUNT(DISTINCT card_id) AS cards_studied, "
            "COALESCE(SUM(activity = 'review'), 0) AS reviews, "
            "COALESCE(SUM(activity = 'quiz'), 0) AS quiz_answered, "
            "COALESCE(SUM(activity = 'quiz' AND correct = 1), 0) AS quiz_correct "
            "FROM study_log"
        ).fetchone()
    except sqlite3.Error as exc:
        raise RuntimeError(f"Failed to read study totals: {exc}") from exc
    finally:
        conn.close()

    return dict(row)


def get_study_dates() -> list[str]:
    """Return every day with study activity as "YYYY-MM-DD", newest first.

    Raises:
        RuntimeError: If the database operation fails.
    """
    conn = _get_connection()
    try:
        rows = conn.execute(
            "SELECT DISTINCT substr(studied_at, 1, 10) AS day "
            "FROM study_log ORDER BY day DESC"
        ).fetchall()
    except sqlite3.Error as exc:
        raise RuntimeError(f"Failed to read study dates: {exc}") from exc
    finally:
        conn.close()

    return [row["day"] for row in rows]
