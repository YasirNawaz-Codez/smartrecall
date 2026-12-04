"""Deck export and import as CSV.

File format: a header row followed by one row per card.

    question,answer,question_type,options

``question_type`` is flashcard (the default when blank), multiple_choice,
true_false or fill_in_blank. ``options`` is only used for multiple choice
and holds a JSON list of four strings, for example
["Nucleus", "Mitochondria", "Ribosome", "Golgi"]. Only the ``question`` and
``answer`` columns are required. Files exported by SmartRecall import back
into an identical deck.
"""

import csv
import io
import json
import re
from typing import Union

from backend.models import card as card_model
from backend.models import deck as deck_model

CSV_COLUMNS = ("question", "answer", "question_type", "options")
MAX_IMPORT_BYTES = 1_000_000
MAX_IMPORT_CARDS = 500

# Excel needs this marker at the start of a UTF-8 file to show accents correctly.
_UTF8_BOM = "﻿"


def export_deck_csv(deck_id: int) -> tuple[str, str]:
    """Return (suggested_filename, csv_text) for a deck.

    Raises:
        ValueError: If deck_id is not an integer or the deck does not exist.
        RuntimeError: If the database operation fails.
    """
    deck = deck_model.get_deck(deck_id)
    if deck is None:
        raise ValueError(f"Deck {deck_id} does not exist.")
    cards = card_model.get_cards(deck_id)

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for card in cards:
        options = json.dumps(card["options"], ensure_ascii=False) if card["options"] else ""
        writer.writerow([card["question"], card["answer"], card["question_type"], options])

    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", deck["name"]).strip("_")[:50] or "deck"
    return f"{safe_name}.csv", _UTF8_BOM + buffer.getvalue()


def _decode(data: Union[bytes, str]) -> str:
    """Return the file contents as text.

    Raises:
        ValueError: If the file is too large or is not UTF-8 text.
    """
    if isinstance(data, str):
        data = data.encode("utf-8")
    if len(data) > MAX_IMPORT_BYTES:
        raise ValueError(
            f"The file is too large. The limit is {MAX_IMPORT_BYTES // 1000} KB."
        )
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The file is not UTF-8 text. Save it as CSV (UTF-8).") from exc


def _row_to_card(row_number: int, row: dict) -> dict:
    """Build a card dict from one CSV row and check it.

    Raises:
        ValueError: With the row number, if the row is not a valid card.
    """
    card: dict = {
        "question": (row.get("question") or "").strip(),
        "answer": (row.get("answer") or "").strip(),
    }
    question_type = (row.get("question_type") or "").strip().lower()
    if question_type:
        card["question_type"] = question_type

    raw_options = (row.get("options") or "").strip()
    if raw_options:
        try:
            card["options"] = json.loads(raw_options)
        except ValueError as exc:
            raise ValueError(
                f'Row {row_number}: options must be a JSON list such as ["a", "b", "c", "d"].'
            ) from exc

    try:
        card_model.validate_cards([card])
    except ValueError as exc:
        raise ValueError(str(exc).replace("Card at index 0", f"Row {row_number}", 1)) from exc
    return card


def parse_deck_csv(data: Union[bytes, str]) -> list[dict]:
    """Read and validate an uploaded CSV, returning its cards.

    Blank rows are skipped. Nothing is saved.

    Raises:
        ValueError: If the file is empty, too large, not UTF-8, missing the
            question or answer column, has too many rows, or has a row that
            is not a valid card (the message names the row).
    """
    # Rows are numbered like a spreadsheet (the header is row 1, and a blank
    # line still counts as a row), so error messages point at the right row.
    rows = enumerate(csv.reader(io.StringIO(_decode(data), newline="")), start=1)
    try:
        header = next(rows, None)
        if header is None:
            raise ValueError("The file is empty.")
        columns = [name.strip().lower() for name in header[1]]
        if "question" not in columns or "answer" not in columns:
            raise ValueError("The first row must have 'question' and 'answer' columns.")

        cards: list[dict] = []
        for row_number, values in rows:
            if not any(value.strip() for value in values):
                continue
            if len(cards) >= MAX_IMPORT_CARDS:
                raise ValueError(f"The file has more than {MAX_IMPORT_CARDS} cards.")
            cards.append(_row_to_card(row_number, dict(zip(columns, values))))
    except csv.Error as exc:
        raise ValueError(f"The file is not valid CSV: {exc}") from exc

    if not cards:
        raise ValueError("The file has no cards.")
    return cards


def import_deck_csv(deck_name: str, data: Union[bytes, str]) -> int:
    """Create a new deck from an uploaded CSV and return its id.

    The whole file is checked before anything is saved, so a bad row never
    leaves a half-imported deck behind.

    Raises:
        ValueError: If the deck name or the file is invalid.
        RuntimeError: If the database operation fails.
    """
    cards = parse_deck_csv(data)
    deck_id = deck_model.create_deck(deck_name)
    card_model.save_cards(deck_id, cards)
    return deck_id
