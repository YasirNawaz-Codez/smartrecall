"""Tests for backend/services/csv_service.py (temporary database only)."""

import csv
import io

import pytest

from backend.models import card, deck
from backend.services import csv_service

OPTIONS = ["Nucleus", "Mitochondria", "Ribosome", "Golgi apparatus"]


def _rows(csv_text):
    """Parse exported CSV text into a list of rows."""
    return list(csv.reader(io.StringIO(csv_text.lstrip("﻿"), newline="")))


@pytest.fixture
def mixed_deck(db_path):
    deck_id = deck.create_deck("Cell Biology: Unit 1 / Review")
    card.save_cards(
        deck_id,
        [
            {"question": "What is ATP, briefly?", "answer": 'The "energy currency"\nof the cell'},
            {"question": "Which makes ATP?", "answer": "Mitochondria",
             "question_type": "multiple_choice", "options": OPTIONS},
            {"question": "DNA is genetic material.", "answer": "True", "question_type": "true_false"},
            {"question": "The ____ makes ATP. ¿Qué?", "answer": "mitochondria",
             "question_type": "fill_in_blank"},
        ],
    )
    return deck_id


# ---------------------------------------------------------------------------
# export_deck_csv
# ---------------------------------------------------------------------------


def test_export_has_a_header_and_one_row_per_card(mixed_deck):
    filename, text = csv_service.export_deck_csv(mixed_deck)

    rows = _rows(text)
    assert rows[0] == ["question", "answer", "question_type", "options"]
    assert len(rows) == 5
    assert rows[2][:3] == ["Which makes ATP?", "Mitochondria", "multiple_choice"]
    assert rows[2][3] == '["Nucleus", "Mitochondria", "Ribosome", "Golgi apparatus"]'
    assert rows[1][2:] == ["flashcard", ""]


def test_export_filename_is_made_safe(mixed_deck):
    filename, _ = csv_service.export_deck_csv(mixed_deck)

    assert filename == "Cell_Biology_Unit_1_Review.csv"


def test_export_filename_falls_back_for_a_name_with_no_usable_characters(db_path):
    deck_id = deck.create_deck("???")

    filename, _ = csv_service.export_deck_csv(deck_id)

    assert filename == "deck.csv"


def test_export_starts_with_a_byte_order_mark_for_excel(mixed_deck):
    _, text = csv_service.export_deck_csv(mixed_deck)

    assert text.startswith("﻿")


def test_export_of_an_empty_deck_is_just_the_header(db_path):
    deck_id = deck.create_deck("Empty")

    _, text = csv_service.export_deck_csv(deck_id)

    assert _rows(text) == [["question", "answer", "question_type", "options"]]


def test_export_rejects_unknown_deck(db_path):
    with pytest.raises(ValueError, match="Deck 99 does not exist"):
        csv_service.export_deck_csv(99)


def test_export_rejects_non_integer_deck_id(db_path):
    with pytest.raises(ValueError, match="deck_id must be an integer"):
        csv_service.export_deck_csv("1")


# ---------------------------------------------------------------------------
# round trip
# ---------------------------------------------------------------------------


def test_an_exported_deck_imports_back_identically(mixed_deck):
    _, text = csv_service.export_deck_csv(mixed_deck)

    new_id = csv_service.import_deck_csv("Copy", text.encode("utf-8"))

    def comparable(deck_id):
        return [
            (c["question"], c["answer"], c["question_type"], c["options"])
            for c in card.get_cards(deck_id)
        ]

    assert new_id != mixed_deck
    assert comparable(new_id) == comparable(mixed_deck)
    assert deck.get_deck(new_id)["name"] == "Copy"


# ---------------------------------------------------------------------------
# import: accepted files
# ---------------------------------------------------------------------------


def test_import_minimal_file_with_only_question_and_answer(db_path):
    deck_id = csv_service.import_deck_csv("Basics", "question,answer\nWhat is 2+2?,4\nCapital of France?,Paris\n")

    assert [(c["question"], c["answer"], c["question_type"]) for c in card.get_cards(deck_id)] == [
        ("What is 2+2?", "4", "flashcard"),
        ("Capital of France?", "Paris", "flashcard"),
    ]


def test_import_accepts_a_byte_order_mark_and_messy_headers(db_path):
    data = "﻿ Question , ANSWER ,Notes\nQ1,A1,ignored\n".encode("utf-8")

    deck_id = csv_service.import_deck_csv("Messy", data)

    assert card.get_cards(deck_id)[0]["answer"] == "A1"


def test_import_skips_blank_rows(db_path):
    deck_id = csv_service.import_deck_csv("Gaps", "question,answer\nQ1,A1\n\n , \nQ2,A2\n")

    assert len(card.get_cards(deck_id)) == 2


def test_import_reads_typed_cards_and_normalizes_the_type_name(db_path):
    text = (
        "question,answer,question_type,options\n"
        'Which makes ATP?,mitochondria, Multiple_Choice ,"[""Nucleus"", ""Mitochondria"", ""Ribosome"", ""Golgi""]"\n'
        "DNA is genetic.,TRUE,true_false,\n"
    )

    deck_id = csv_service.import_deck_csv("Typed", text)

    cards = card.get_cards(deck_id)
    assert cards[0]["question_type"] == "multiple_choice"
    assert cards[0]["answer"] == "Mitochondria"
    assert cards[1]["answer"] == "True"


def test_import_handles_quoted_commas_and_new_lines(db_path):
    deck_id = csv_service.import_deck_csv("Quotes", 'question,answer\n"One, two","Line 1\nLine 2"\n')

    saved = card.get_cards(deck_id)[0]
    assert saved["question"] == "One, two"
    assert saved["answer"] == "Line 1\nLine 2"


def test_import_accepts_text_as_well_as_bytes(db_path):
    deck_id = csv_service.import_deck_csv("Text", "question,answer\nQ,A\n")

    assert len(card.get_cards(deck_id)) == 1


# ---------------------------------------------------------------------------
# import: rejected files
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, message",
    [
        ("", "The file is empty"),
        ("question,answer\n", "has no cards"),
        ("question,answer\n,\n,\n", "has no cards"),
        ("front,back\nQ,A\n", "'question' and 'answer' columns"),
        ("question\nQ\n", "'question' and 'answer' columns"),
        ("question,answer\nQ,\n", "Row 2 has no valid 'answer'"),
        ("question,answer\nQ1,A1\n,A2\n", "Row 3 has no valid 'question'"),
        ("question,answer\nonly one cell\n", "Row 2 has no valid 'answer'"),
        ("question,answer,question_type\nQ,A,essay\n", "Row 2 has an invalid 'question_type'"),
        ("question,answer,question_type\nQ,maybe,true_false\n", "Row 2 is true/false"),
        ("question,answer,question_type,options\nQ,A,multiple_choice,\n", "Row 2 needs 'options'"),
        ("question,answer,question_type,options\nQ,A,multiple_choice,not json\n", "Row 2: options must be a JSON list"),
        ('question,answer,question_type,options\nQ,A,multiple_choice,"[""A"", ""B""]"\n', "Row 2 needs 'options'"),
        ('question,answer,question_type,options\nQ,Z,multiple_choice,"[""A"", ""B"", ""C"", ""D""]"\n', "not one of its 'options'"),
    ],
)
def test_import_rejects_bad_files_with_a_clear_message(db_path, text, message):
    with pytest.raises(ValueError, match=message):
        csv_service.import_deck_csv("Bad", text)

    assert deck.list_decks() == []  # nothing half-imported


def test_import_reports_the_spreadsheet_row_number_after_blank_rows(db_path):
    text = "question,answer\nQ1,A1\n\nQ2,\n"

    with pytest.raises(ValueError, match="Row 4 has no valid 'answer'"):
        csv_service.import_deck_csv("Bad", text)


def test_import_rejects_files_that_are_not_utf8(db_path):
    with pytest.raises(ValueError, match="not UTF-8"):
        csv_service.import_deck_csv("Latin", "question,answer\nCafé,A\n".encode("latin-1"))


def test_import_rejects_files_over_the_size_limit(db_path):
    data = b"question,answer\n" + b"a" * csv_service.MAX_IMPORT_BYTES

    with pytest.raises(ValueError, match="too large"):
        csv_service.import_deck_csv("Huge", data)


def test_import_rejects_too_many_cards(db_path):
    rows = "".join(f"Q{n},A{n}\n" for n in range(csv_service.MAX_IMPORT_CARDS + 1))

    with pytest.raises(ValueError, match="more than 500 cards"):
        csv_service.import_deck_csv("Big", "question,answer\n" + rows)


def test_import_accepts_exactly_the_card_limit(db_path):
    rows = "".join(f"Q{n},A{n}\n" for n in range(csv_service.MAX_IMPORT_CARDS))

    deck_id = csv_service.import_deck_csv("Max", "question,answer\n" + rows)

    assert len(card.get_cards(deck_id)) == csv_service.MAX_IMPORT_CARDS


def test_import_rejects_a_cell_larger_than_the_csv_limit(db_path):
    text = "question,answer\n" + "x" * 200_000 + ",A\n"

    with pytest.raises(ValueError, match="not valid CSV"):
        csv_service.import_deck_csv("Huge cell", text)


@pytest.mark.parametrize("bad_name", ["", "   ", None])
def test_import_rejects_a_bad_deck_name_without_saving_cards(db_path, bad_name):
    with pytest.raises(ValueError, match="Deck name"):
        csv_service.import_deck_csv(bad_name, "question,answer\nQ,A\n")
