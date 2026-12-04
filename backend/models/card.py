"""Card model: all database access for the ``cards`` table."""

import json
import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Optional

_DEFAULT_DB_PATH = (
    Path(__file__).resolve().parents[2] / "database" / "smartrecall.db"
)

QUESTION_TYPES = ("flashcard", "multiple_choice", "true_false", "fill_in_blank")
RATINGS = ("easy", "medium", "hard")
_MULTIPLE_CHOICE_OPTION_COUNT = 4
_CARD_COLUMNS = (
    "id, deck_id, question, answer, difficulty, next_review_date, "
    "question_type, options"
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


def _validate_options(index: int, options: object) -> list[str]:
    """Check a multiple-choice options list and return it with whitespace trimmed.

    Raises:
        ValueError: Unless options is a list of exactly four distinct,
            non-empty strings.
    """
    message = (
        f"Card at index {index} needs 'options': a list of exactly "
        f"{_MULTIPLE_CHOICE_OPTION_COUNT} distinct, non-empty strings."
    )
    if not isinstance(options, list) or len(options) != _MULTIPLE_CHOICE_OPTION_COUNT:
        raise ValueError(message)
    cleaned: list[str] = []
    for option in options:
        if not isinstance(option, str) or not option.strip():
            raise ValueError(message)
        cleaned.append(option.strip())
    if len({option.casefold() for option in cleaned}) != len(cleaned):
        raise ValueError(message)
    return cleaned


def _validate_type_fields(
    index: int, card: dict, answer: str
) -> tuple[str, str, Optional[str]]:
    """Check question_type and options for one card.

    Returns:
        (question_type, answer, options_json). The answer is normalized:
        "True"/"False" for true/false questions, and the exact option text
        for multiple-choice questions. options_json is None unless the card
        is multiple choice.

    Raises:
        ValueError: If the type is unknown or does not fit the answer/options.
    """
    question_type = card.get("question_type")
    if question_type is None:
        question_type = "flashcard"
    if question_type not in QUESTION_TYPES:
        raise ValueError(f"Card at index {index} has an invalid 'question_type'.")

    if question_type == "true_false":
        normalized = answer.casefold()
        if normalized not in ("true", "false"):
            raise ValueError(
                f"Card at index {index} is true/false but its 'answer' is "
                "not 'True' or 'False'."
            )
        return question_type, normalized.capitalize(), None

    if question_type == "multiple_choice":
        options = _validate_options(index, card.get("options"))
        matches = [option for option in options if option.casefold() == answer.casefold()]
        if not matches:
            raise ValueError(
                f"Card at index {index} has an 'answer' that is not one of its 'options'."
            )
        return question_type, matches[0], json.dumps(options)

    return question_type, answer, None


def validate_cards(cards: list[dict]) -> list[tuple[str, str, str, Optional[str]]]:
    """Check every card is well formed.

    A card needs a non-empty question and answer. It may also carry a
    ``question_type`` (default "flashcard") and, for multiple choice, an
    ``options`` list. Other keys are ignored.

    Returns:
        A list of (question, answer, question_type, options_json) tuples
        ready for insertion.

    Raises:
        ValueError: If cards is empty or any card is malformed.
    """
    if not isinstance(cards, list) or not cards:
        raise ValueError("cards must be a non-empty list of dicts.")

    rows: list[tuple[str, str, str, Optional[str]]] = []
    for index, card in enumerate(cards):
        if not isinstance(card, dict):
            raise ValueError(f"Card at index {index} is not a dict.")
        question = card.get("question")
        answer = card.get("answer")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Card at index {index} has no valid 'question'.")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError(f"Card at index {index} has no valid 'answer'.")
        question_type, answer_text, options_json = _validate_type_fields(
            index, card, answer.strip()
        )
        rows.append((question.strip(), answer_text, question_type, options_json))
    return rows


def _row_to_card(row: sqlite3.Row) -> dict:
    """Turn a database row into a card dict, decoding the options JSON.

    Raises:
        RuntimeError: If the stored options are not a JSON list.
    """
    card = dict(row)
    raw_options = card["options"]
    if raw_options is not None:
        try:
            options = json.loads(raw_options)
        except ValueError as exc:
            raise RuntimeError(
                f"Card {card['id']} has corrupted options: {exc}"
            ) from exc
        if not isinstance(options, list):
            raise RuntimeError(f"Card {card['id']} has corrupted options.")
        card["options"] = options
    return card


def _require_card_id(card_id: object) -> None:
    """Raise ValueError unless card_id is a plain integer."""
    if not isinstance(card_id, int) or isinstance(card_id, bool):
        raise ValueError("card_id must be an integer.")


def save_cards(deck_id: int, cards: list[dict]) -> None:
    """Save a list of card dicts to the given deck.

    Each dict needs "question" and "answer". It may also have
    "question_type" ("flashcard" by default, "multiple_choice",
    "true_false" or "fill_in_blank") and, for multiple choice, an "options"
    list of exactly four strings that includes the answer.

    All cards are saved in a single transaction: either all succeed or
    none are stored.

    Raises:
        ValueError: If deck_id or cards are invalid.
        RuntimeError: If the deck does not exist or the database fails.
    """
    if not isinstance(deck_id, int) or isinstance(deck_id, bool):
        raise ValueError("deck_id must be an integer.")
    rows = validate_cards(cards)

    conn = _get_connection()
    try:
        with conn:
            conn.executemany(
                "INSERT INTO cards (deck_id, question, answer, question_type, options) "
                "VALUES (?, ?, ?, ?, ?)",
                [
                    (deck_id, question, answer, question_type, options_json)
                    for question, answer, question_type, options_json in rows
                ],
            )
    except sqlite3.IntegrityError as exc:
        raise RuntimeError(
            f"Could not save cards; deck {deck_id} may not exist: {exc}"
        ) from exc
    except sqlite3.Error as exc:
        raise RuntimeError(f"Failed to save cards: {exc}") from exc
    finally:
        conn.close()


def get_cards(deck_id: int, question_type: Optional[str] = None) -> list[dict]:
    """Return the cards for a deck as a list of dicts (empty if none).

    Each dict has: id, deck_id, question, answer, difficulty,
    next_review_date, question_type, options. ``options`` is a list of
    strings for multiple-choice cards and None for every other type.

    Args:
        deck_id: The deck to read.
        question_type: If given, only cards of this type are returned.

    Raises:
        ValueError: If deck_id is not an integer or question_type is unknown.
        RuntimeError: If the database operation fails.
    """
    if not isinstance(deck_id, int) or isinstance(deck_id, bool):
        raise ValueError("deck_id must be an integer.")
    if question_type is not None and question_type not in QUESTION_TYPES:
        raise ValueError(f"Unknown question_type: {question_type!r}.")

    query = f"SELECT {_CARD_COLUMNS} FROM cards WHERE deck_id = ?"
    params: tuple = (deck_id,)
    if question_type is not None:
        query += " AND question_type = ?"
        params = (deck_id, question_type)
    query += " ORDER BY id"

    conn = _get_connection()
    try:
        rows = conn.execute(query, params).fetchall()
    except sqlite3.Error as exc:
        raise RuntimeError(
            f"Failed to fetch cards for deck {deck_id}: {exc}"
        ) from exc
    finally:
        conn.close()

    return [_row_to_card(row) for row in rows]


def get_card(card_id: int) -> Optional[dict]:
    """Return one card as a dict (same keys as get_cards), or None if not found.

    Raises:
        ValueError: If card_id is not an integer.
        RuntimeError: If the database operation fails.
    """
    _require_card_id(card_id)

    conn = _get_connection()
    try:
        row = conn.execute(
            f"SELECT {_CARD_COLUMNS} FROM cards WHERE id = ?", (card_id,)
        ).fetchone()
    except sqlite3.Error as exc:
        raise RuntimeError(f"Failed to fetch card {card_id}: {exc}") from exc
    finally:
        conn.close()

    return _row_to_card(row) if row is not None else None


def update_card_review(card_id: int, difficulty: str, next_review_date: str) -> None:
    """Record a spaced-repetition rating on a card.

    Args:
        card_id: The card to update.
        difficulty: The rating: "easy", "medium" or "hard".
        next_review_date: The next review day as a "YYYY-MM-DD" string.

    Raises:
        ValueError: If an argument is invalid or the card does not exist.
        RuntimeError: If the database operation fails.
    """
    _require_card_id(card_id)
    if difficulty not in RATINGS:
        raise ValueError(f"difficulty must be one of {', '.join(RATINGS)}.")
    try:
        date.fromisoformat(next_review_date)
    except (TypeError, ValueError) as exc:
        raise ValueError("next_review_date must be a YYYY-MM-DD string.") from exc

    conn = _get_connection()
    try:
        with conn:
            cursor = conn.execute(
                "UPDATE cards SET difficulty = ?, next_review_date = ? WHERE id = ?",
                (difficulty, next_review_date, card_id),
            )
    except sqlite3.Error as exc:
        raise RuntimeError(f"Failed to update card {card_id}: {exc}") from exc
    finally:
        conn.close()

    if cursor.rowcount == 0:
        raise ValueError(f"Card {card_id} does not exist.")
