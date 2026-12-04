"""Tests for backend/models/deck.py and backend/models/card.py.

Every test runs against a temporary SQLite database created in tmp_path from
the real database/schema.sql. The real database/smartrecall.db is never used.
"""

import sqlite3
from pathlib import Path

import pytest

from backend.models import card, deck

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


def _sample_cards():
    return [
        {"question": "What is ATP?", "answer": "The cell's energy currency."},
        {"question": "What is DNA?", "answer": "Genetic material."},
    ]


# ---------------------------------------------------------------------------
# deck.create_deck
# ---------------------------------------------------------------------------


def test_create_deck_returns_integer_id(db_path):
    deck_id = deck.create_deck("Biology 101")

    assert isinstance(deck_id, int)
    assert deck_id == 1


def test_create_deck_ids_increment(db_path):
    first = deck.create_deck("First")
    second = deck.create_deck("Second")

    assert second == first + 1


def test_create_deck_strips_whitespace(db_path):
    deck_id = deck.create_deck("  Chemistry  ")

    assert deck.get_deck(deck_id) == {"id": deck_id, "name": "Chemistry"}


def test_create_deck_allows_duplicate_names(db_path):
    first = deck.create_deck("Same Name")
    second = deck.create_deck("Same Name")

    assert first != second


def test_create_deck_stores_special_characters(db_path):
    name = "Café 'quotes' \"double\"; DROP TABLE decks;--"
    deck_id = deck.create_deck(name)

    assert deck.get_deck(deck_id)["name"] == name
    # The decks table must still exist and be usable.
    assert deck.create_deck("Still works") > deck_id


@pytest.mark.parametrize("bad_name", ["", "   ", "\n\t", None, 123, ["x"]])
def test_create_deck_rejects_invalid_name(db_path, bad_name):
    with pytest.raises(ValueError, match="non-empty string"):
        deck.create_deck(bad_name)


def test_create_deck_invalid_name_saves_nothing(db_path):
    with pytest.raises(ValueError):
        deck.create_deck("   ")

    conn = sqlite3.connect(db_path)
    try:
        count = conn.execute("SELECT COUNT(*) FROM decks").fetchone()[0]
    finally:
        conn.close()
    assert count == 0


def test_create_deck_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to create deck"):
        deck.create_deck("Biology")


def test_create_deck_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        deck.create_deck("Biology")


# ---------------------------------------------------------------------------
# deck.get_deck
# ---------------------------------------------------------------------------


def test_get_deck_returns_id_and_name_only(db_path):
    deck_id = deck.create_deck("Biology 101")

    result = deck.get_deck(deck_id)

    assert result == {"id": deck_id, "name": "Biology 101"}
    assert set(result.keys()) == {"id", "name"}


def test_get_deck_returns_correct_deck_among_many(db_path):
    deck.create_deck("One")
    target = deck.create_deck("Two")
    deck.create_deck("Three")

    assert deck.get_deck(target)["name"] == "Two"


def test_get_deck_returns_none_when_not_found(db_path):
    assert deck.get_deck(9999) is None


@pytest.mark.parametrize("bad_id", ["1", None, 1.5, True, [1]])
def test_get_deck_rejects_non_integer_id(db_path, bad_id):
    with pytest.raises(ValueError, match="integer"):
        deck.get_deck(bad_id)


def test_get_deck_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to fetch deck"):
        deck.get_deck(1)


def test_get_deck_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        deck.get_deck(1)


# ---------------------------------------------------------------------------
# card.save_cards
# ---------------------------------------------------------------------------


def test_save_cards_stores_all_cards(db_path):
    deck_id = deck.create_deck("Biology")

    result = card.save_cards(deck_id, _sample_cards())

    assert result is None
    assert len(card.get_cards(deck_id)) == 2


def test_save_cards_strips_whitespace(db_path):
    deck_id = deck.create_deck("Biology")

    card.save_cards(deck_id, [{"question": "  Q?  ", "answer": "\tA.\n"}])

    saved = card.get_cards(deck_id)[0]
    assert saved["question"] == "Q?"
    assert saved["answer"] == "A."


def test_save_cards_ignores_extra_keys(db_path):
    deck_id = deck.create_deck("Biology")

    card.save_cards(
        deck_id, [{"question": "Q", "answer": "A", "difficulty": "hard", "x": 1}]
    )

    saved = card.get_cards(deck_id)[0]
    assert saved["difficulty"] == "medium"


def test_save_cards_stores_special_characters(db_path):
    deck_id = deck.create_deck("Languages")
    question = "¿Qué significa 'hola'? \"Hello\"; DROP TABLE cards;--"
    answer = "こんにちは / مرحبا"

    card.save_cards(deck_id, [{"question": question, "answer": answer}])

    saved = card.get_cards(deck_id)[0]
    assert saved["question"] == question
    assert saved["answer"] == answer


def test_save_cards_handles_large_batch(db_path):
    deck_id = deck.create_deck("Big")
    cards = [{"question": f"Q{i}", "answer": f"A{i}"} for i in range(500)]

    card.save_cards(deck_id, cards)

    assert len(card.get_cards(deck_id)) == 500


def test_save_cards_appends_to_existing_cards(db_path):
    deck_id = deck.create_deck("Biology")

    card.save_cards(deck_id, [{"question": "Q1", "answer": "A1"}])
    card.save_cards(deck_id, [{"question": "Q2", "answer": "A2"}])

    assert [c["question"] for c in card.get_cards(deck_id)] == ["Q1", "Q2"]


@pytest.mark.parametrize("bad_cards", [[], None, "not a list", {"question": "Q"}])
def test_save_cards_rejects_empty_or_non_list(db_path, bad_cards):
    deck_id = deck.create_deck("Biology")

    with pytest.raises(ValueError, match="non-empty list"):
        card.save_cards(deck_id, bad_cards)


def test_save_cards_rejects_non_dict_card(db_path):
    deck_id = deck.create_deck("Biology")

    with pytest.raises(ValueError, match="index 1 is not a dict"):
        card.save_cards(deck_id, [{"question": "Q", "answer": "A"}, "oops"])


@pytest.mark.parametrize(
    "bad_card",
    [
        {"answer": "A"},
        {"question": "", "answer": "A"},
        {"question": "   ", "answer": "A"},
        {"question": None, "answer": "A"},
        {"question": 5, "answer": "A"},
    ],
)
def test_save_cards_rejects_invalid_question(db_path, bad_card):
    deck_id = deck.create_deck("Biology")

    with pytest.raises(ValueError, match="no valid 'question'"):
        card.save_cards(deck_id, [bad_card])


@pytest.mark.parametrize(
    "bad_card",
    [
        {"question": "Q"},
        {"question": "Q", "answer": ""},
        {"question": "Q", "answer": "   "},
        {"question": "Q", "answer": None},
        {"question": "Q", "answer": 5},
    ],
)
def test_save_cards_rejects_invalid_answer(db_path, bad_card):
    deck_id = deck.create_deck("Biology")

    with pytest.raises(ValueError, match="no valid 'answer'"):
        card.save_cards(deck_id, [bad_card])


def test_save_cards_is_all_or_nothing(db_path):
    deck_id = deck.create_deck("Biology")
    cards = [
        {"question": "Good Q", "answer": "Good A"},
        {"question": "Bad Q"},
    ]

    with pytest.raises(ValueError):
        card.save_cards(deck_id, cards)

    assert card.get_cards(deck_id) == []


@pytest.mark.parametrize("bad_id", ["1", None, 1.5, True])
def test_save_cards_rejects_non_integer_deck_id(db_path, bad_id):
    with pytest.raises(ValueError, match="integer"):
        card.save_cards(bad_id, _sample_cards())


def test_save_cards_raises_runtime_error_for_nonexistent_deck(db_path):
    with pytest.raises(RuntimeError, match="deck 9999 may not exist"):
        card.save_cards(9999, _sample_cards())

    assert card.get_cards(9999) == []


def test_save_cards_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to save cards"):
        card.save_cards(1, _sample_cards())


def test_save_cards_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        card.save_cards(1, _sample_cards())


# ---------------------------------------------------------------------------
# card.get_cards
# ---------------------------------------------------------------------------


def test_get_cards_returns_full_card_dicts(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, [{"question": "What is ATP?", "answer": "Energy."}])

    result = card.get_cards(deck_id)

    assert result == [
        {
            "id": 1,
            "deck_id": deck_id,
            "question": "What is ATP?",
            "answer": "Energy.",
            "difficulty": "medium",
            "next_review_date": None,
            "question_type": "flashcard",
            "options": None,
        }
    ]


def test_get_cards_returns_cards_in_saved_order(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, _sample_cards())

    questions = [c["question"] for c in card.get_cards(deck_id)]

    assert questions == ["What is ATP?", "What is DNA?"]


def test_get_cards_only_returns_cards_for_requested_deck(db_path):
    first = deck.create_deck("First")
    second = deck.create_deck("Second")
    card.save_cards(first, [{"question": "Q1", "answer": "A1"}])
    card.save_cards(second, [{"question": "Q2", "answer": "A2"}])

    result = card.get_cards(second)

    assert len(result) == 1
    assert result[0]["question"] == "Q2"
    assert result[0]["deck_id"] == second


def test_get_cards_returns_empty_list_for_deck_without_cards(db_path):
    deck_id = deck.create_deck("Empty")

    assert card.get_cards(deck_id) == []


def test_get_cards_returns_empty_list_for_unknown_deck(db_path):
    assert card.get_cards(9999) == []


@pytest.mark.parametrize("bad_id", ["1", None, 1.5, True])
def test_get_cards_rejects_non_integer_deck_id(db_path, bad_id):
    with pytest.raises(ValueError, match="integer"):
        card.get_cards(bad_id)


def test_get_cards_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to fetch cards"):
        card.get_cards(1)


def test_get_cards_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        card.get_cards(1)


# ---------------------------------------------------------------------------
# Shared behaviour
# ---------------------------------------------------------------------------


def test_models_use_default_path_when_env_var_not_set(monkeypatch):
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    opened = []

    def fake_connect(path):
        opened.append(path)
        raise sqlite3.OperationalError("blocked for test")

    monkeypatch.setattr(sqlite3, "connect", fake_connect)

    with pytest.raises(RuntimeError):
        deck.get_deck(1)
    with pytest.raises(RuntimeError):
        card.get_cards(1)

    assert opened == [str(_REAL_DB_PATH), str(_REAL_DB_PATH)]


# ---------------------------------------------------------------------------
# deck.list_decks
# ---------------------------------------------------------------------------


def test_list_decks_returns_empty_list_when_no_decks(db_path):
    assert deck.list_decks() == []


def test_list_decks_returns_newest_first_with_card_counts(db_path):
    first = deck.create_deck("First")
    second = deck.create_deck("Second")
    deck.create_deck("Empty")
    card.save_cards(first, _sample_cards())
    card.save_cards(second, _sample_cards()[:1])

    result = deck.list_decks()

    assert [d["name"] for d in result] == ["Empty", "Second", "First"]
    assert [d["card_count"] for d in result] == [0, 1, 2]
    assert set(result[0].keys()) == {"id", "name", "created_at", "card_count"}


def test_list_decks_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to list decks"):
        deck.list_decks()


def test_list_decks_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        deck.list_decks()


# ---------------------------------------------------------------------------
# card question types and options
# ---------------------------------------------------------------------------


def _multiple_choice_card(**overrides):
    data = {
        "question": "Which organelle makes ATP?",
        "answer": "Mitochondria",
        "question_type": "multiple_choice",
        "options": ["Nucleus", "Mitochondria", "Ribosome", "Golgi apparatus"],
    }
    data.update(overrides)
    return data


def test_cards_default_to_flashcard_type_without_options(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, [{"question": "Q", "answer": "A"}])

    saved = card.get_cards(deck_id)[0]

    assert saved["question_type"] == "flashcard"
    assert saved["options"] is None


def test_none_question_type_is_treated_as_flashcard(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, [{"question": "Q", "answer": "A", "question_type": None}])

    assert card.get_cards(deck_id)[0]["question_type"] == "flashcard"


def test_multiple_choice_card_round_trips_options(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, [_multiple_choice_card()])

    saved = card.get_cards(deck_id)[0]

    assert saved["question_type"] == "multiple_choice"
    assert saved["options"] == ["Nucleus", "Mitochondria", "Ribosome", "Golgi apparatus"]
    assert saved["answer"] == "Mitochondria"


def test_multiple_choice_answer_is_matched_to_option_text(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, [_multiple_choice_card(answer="  MITOCHONDRIA ")])

    assert card.get_cards(deck_id)[0]["answer"] == "Mitochondria"


def test_multiple_choice_options_are_trimmed(db_path):
    deck_id = deck.create_deck("Biology")
    options = [" A ", "B", "C ", " D"]
    card.save_cards(deck_id, [_multiple_choice_card(answer="A", options=options)])

    assert card.get_cards(deck_id)[0]["options"] == ["A", "B", "C", "D"]


@pytest.mark.parametrize(
    "bad_options",
    [
        None,
        "Nucleus, Mitochondria, Ribosome, Golgi",
        ["Nucleus", "Mitochondria", "Ribosome"],
        ["Nucleus", "Mitochondria", "Ribosome", "Golgi", "Lysosome"],
        ["Nucleus", "Mitochondria", "Ribosome", "mitochondria"],
        ["Nucleus", "Mitochondria", "Ribosome", "  "],
        ["Nucleus", "Mitochondria", "Ribosome", 4],
    ],
)
def test_multiple_choice_rejects_bad_options(db_path, bad_options):
    deck_id = deck.create_deck("Biology")

    with pytest.raises(ValueError, match="needs 'options'"):
        card.save_cards(deck_id, [_multiple_choice_card(options=bad_options)])

    assert card.get_cards(deck_id) == []


def test_multiple_choice_rejects_answer_not_in_options(db_path):
    deck_id = deck.create_deck("Biology")

    with pytest.raises(ValueError, match="not one of its 'options'"):
        card.save_cards(deck_id, [_multiple_choice_card(answer="Chloroplast")])


@pytest.mark.parametrize("given, stored", [("true", "True"), (" FALSE ", "False"), ("True", "True")])
def test_true_false_answer_is_normalized(db_path, given, stored):
    deck_id = deck.create_deck("Biology")
    card.save_cards(
        deck_id,
        [{"question": "DNA is a protein.", "answer": given, "question_type": "true_false"}],
    )

    saved = card.get_cards(deck_id)[0]

    assert saved["answer"] == stored
    assert saved["options"] is None


def test_true_false_rejects_other_answers(db_path):
    deck_id = deck.create_deck("Biology")

    with pytest.raises(ValueError, match="'True' or 'False'"):
        card.save_cards(
            deck_id,
            [{"question": "Q", "answer": "maybe", "question_type": "true_false"}],
        )


def test_fill_in_blank_card_is_stored(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(
        deck_id,
        [{"question": "The ____ makes ATP.", "answer": "mitochondria",
          "question_type": "fill_in_blank"}],
    )

    saved = card.get_cards(deck_id)[0]

    assert saved["question_type"] == "fill_in_blank"
    assert saved["answer"] == "mitochondria"
    assert saved["options"] is None


def test_options_are_ignored_for_non_multiple_choice_cards(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, [{"question": "Q", "answer": "A", "options": ["x", "y", "z", "w"]}])

    assert card.get_cards(deck_id)[0]["options"] is None


@pytest.mark.parametrize("bad_type", ["essay", "", 7, ["multiple_choice"]])
def test_save_cards_rejects_unknown_question_type(db_path, bad_type):
    deck_id = deck.create_deck("Biology")

    with pytest.raises(ValueError, match="invalid 'question_type'"):
        card.save_cards(deck_id, [{"question": "Q", "answer": "A", "question_type": bad_type}])


def test_save_cards_with_one_bad_typed_card_saves_nothing(db_path):
    deck_id = deck.create_deck("Biology")

    with pytest.raises(ValueError):
        card.save_cards(
            deck_id,
            [{"question": "Q", "answer": "A"}, _multiple_choice_card(answer="Nope")],
        )

    assert card.get_cards(deck_id) == []


def test_validate_cards_returns_ready_to_insert_rows():
    rows = card.validate_cards([_multiple_choice_card(), {"question": " Q ", "answer": " A "}])

    assert rows[0][:3] == ("Which organelle makes ATP?", "Mitochondria", "multiple_choice")
    assert rows[0][3] == '["Nucleus", "Mitochondria", "Ribosome", "Golgi apparatus"]'
    assert rows[1] == ("Q", "A", "flashcard", None)


def test_get_cards_can_filter_by_question_type(db_path):
    deck_id = deck.create_deck("Mixed")
    card.save_cards(
        deck_id,
        [
            {"question": "Flip", "answer": "Card"},
            _multiple_choice_card(),
            {"question": "TF", "answer": "true", "question_type": "true_false"},
        ],
    )

    assert [c["question"] for c in card.get_cards(deck_id, "true_false")] == ["TF"]
    assert len(card.get_cards(deck_id, "multiple_choice")) == 1
    assert card.get_cards(deck_id, "fill_in_blank") == []
    assert len(card.get_cards(deck_id)) == 3


def test_get_cards_rejects_unknown_question_type(db_path):
    with pytest.raises(ValueError, match="Unknown question_type"):
        card.get_cards(1, "essay")


@pytest.mark.parametrize("stored", ["not json", '{"a": 1}'])
def test_get_cards_raises_runtime_error_for_corrupted_options(db_path, stored):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, [_multiple_choice_card()])
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE cards SET options = ?", (stored,))
    conn.commit()
    conn.close()

    with pytest.raises(RuntimeError, match="corrupted options"):
        card.get_cards(deck_id)


# ---------------------------------------------------------------------------
# card.get_card
# ---------------------------------------------------------------------------


def test_get_card_returns_the_card(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, _sample_cards())

    result = card.get_card(2)

    assert result["question"] == "What is DNA?"
    assert result["deck_id"] == deck_id
    assert set(result.keys()) == {
        "id", "deck_id", "question", "answer", "difficulty",
        "next_review_date", "question_type", "options",
    }


def test_get_card_returns_none_when_not_found(db_path):
    assert card.get_card(404) is None


@pytest.mark.parametrize("bad_id", ["1", 1.5, None, True])
def test_get_card_rejects_non_integer_id(db_path, bad_id):
    with pytest.raises(ValueError, match="card_id must be an integer"):
        card.get_card(bad_id)


def test_get_card_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to fetch card"):
        card.get_card(1)


def test_get_card_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        card.get_card(1)


# ---------------------------------------------------------------------------
# card.update_card_review
# ---------------------------------------------------------------------------


def test_update_card_review_saves_rating_and_date(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, _sample_cards())

    card.update_card_review(1, "easy", "2026-12-04")

    first, second = card.get_cards(deck_id)
    assert first["difficulty"] == "easy"
    assert first["next_review_date"] == "2026-12-04"
    assert second["difficulty"] == "medium"
    assert second["next_review_date"] is None


def test_update_card_review_rejects_unknown_card(db_path):
    with pytest.raises(ValueError, match="Card 99 does not exist"):
        card.update_card_review(99, "easy", "2026-12-04")


@pytest.mark.parametrize("bad_id", ["1", None, True])
def test_update_card_review_rejects_non_integer_id(db_path, bad_id):
    with pytest.raises(ValueError, match="card_id must be an integer"):
        card.update_card_review(bad_id, "easy", "2026-12-04")


@pytest.mark.parametrize("bad_rating", ["Easy", "", "impossible", None])
def test_update_card_review_rejects_bad_rating(db_path, bad_rating):
    with pytest.raises(ValueError, match="difficulty must be one of"):
        card.update_card_review(1, bad_rating, "2026-12-04")


@pytest.mark.parametrize("bad_date", ["tomorrow", "2026-13-45", "", None, 20261204])
def test_update_card_review_rejects_bad_date(db_path, bad_date):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        card.update_card_review(1, "easy", bad_date)


def test_update_card_review_leaves_card_unchanged_on_bad_input(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, _sample_cards())

    with pytest.raises(ValueError):
        card.update_card_review(1, "hard", "not-a-date")

    assert card.get_card(1)["difficulty"] == "medium"


def test_update_card_review_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to update card"):
        card.update_card_review(1, "easy", "2026-12-04")


def test_update_card_review_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        card.update_card_review(1, "easy", "2026-12-04")
