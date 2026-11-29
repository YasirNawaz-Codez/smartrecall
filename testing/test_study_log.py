"""Tests for backend/models/study_log.py (temporary database only)."""

import sqlite3
from datetime import datetime

import pytest

from backend.models import card, deck, study_log
from testing.conftest import query_rows


@pytest.fixture
def card_ids(db_path):
    """Create a deck with three cards and return their ids."""
    deck_id = deck.create_deck("Biology")
    card.save_cards(
        deck_id,
        [{"question": f"Q{n}", "answer": f"A{n}"} for n in range(1, 4)],
    )
    return [c["id"] for c in card.get_cards(deck_id)]


def _log_rows(db_path):
    return query_rows(
        db_path,
        "SELECT card_id, activity, correct, rating, studied_at FROM study_log ORDER BY id",
    )


# ---------------------------------------------------------------------------
# log_review
# ---------------------------------------------------------------------------


def test_log_review_stores_rating_and_timestamp(db_path, card_ids):
    study_log.log_review(card_ids[0], "hard", "2026-11-02T09:30:00")

    assert _log_rows(db_path) == [(card_ids[0], "review", None, "hard", "2026-11-02T09:30:00")]


def test_log_review_uses_the_current_time_by_default(db_path, card_ids):
    study_log.log_review(card_ids[0], "easy")

    stamp = _log_rows(db_path)[0][4]
    assert datetime.fromisoformat(stamp)  # a valid ISO date-time


def test_log_review_normalizes_a_date_only_timestamp(db_path, card_ids):
    study_log.log_review(card_ids[0], "easy", "2026-11-02")

    assert _log_rows(db_path)[0][4] == "2026-11-02T00:00:00"


@pytest.mark.parametrize("bad_id", ["1", None, 1.5, True])
def test_log_review_rejects_non_integer_card_id(db_path, bad_id):
    with pytest.raises(ValueError, match="card_id must be an integer"):
        study_log.log_review(bad_id, "easy")


@pytest.mark.parametrize("bad_rating", ["Easy", "", None, "correct"])
def test_log_review_rejects_bad_rating(db_path, card_ids, bad_rating):
    with pytest.raises(ValueError, match="rating must be one of"):
        study_log.log_review(card_ids[0], bad_rating)

    assert _log_rows(db_path) == []


@pytest.mark.parametrize("bad_stamp", ["yesterday", "", 5])
def test_log_review_rejects_bad_timestamp(db_path, card_ids, bad_stamp):
    with pytest.raises(ValueError, match="studied_at must be an ISO"):
        study_log.log_review(card_ids[0], "easy", bad_stamp)


def test_log_review_raises_runtime_error_for_unknown_card(db_path):
    with pytest.raises(RuntimeError, match="card may not exist"):
        study_log.log_review(999, "easy")


def test_log_review_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to log study activity"):
        study_log.log_review(1, "easy")


def test_log_review_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        study_log.log_review(1, "easy")


# ---------------------------------------------------------------------------
# log_quiz_answers
# ---------------------------------------------------------------------------


def test_log_quiz_answers_stores_one_row_per_answer(db_path, card_ids):
    study_log.log_quiz_answers(
        [(card_ids[0], True), (card_ids[1], False)], "2026-11-02T10:00:00"
    )

    assert _log_rows(db_path) == [
        (card_ids[0], "quiz", 1, None, "2026-11-02T10:00:00"),
        (card_ids[1], "quiz", 0, None, "2026-11-02T10:00:00"),
    ]


def test_log_quiz_answers_with_empty_list_does_nothing(unopenable_db):
    # No database access at all, so even an unopenable path is fine.
    study_log.log_quiz_answers([])


def test_log_quiz_answers_rejects_non_list(db_path):
    with pytest.raises(ValueError, match="results must be a list"):
        study_log.log_quiz_answers("nope")


@pytest.mark.parametrize("bad_correct", [1, "yes", None])
def test_log_quiz_answers_rejects_non_boolean_correct(db_path, card_ids, bad_correct):
    with pytest.raises(ValueError, match="correct must be True or False"):
        study_log.log_quiz_answers([(card_ids[0], bad_correct)])


def test_log_quiz_answers_rejects_bad_card_id(db_path):
    with pytest.raises(ValueError, match="card_id must be an integer"):
        study_log.log_quiz_answers([("1", True)])


def test_log_quiz_answers_is_all_or_nothing(db_path, card_ids):
    with pytest.raises(RuntimeError, match="card may not exist"):
        study_log.log_quiz_answers([(card_ids[0], True), (999, True)])

    assert _log_rows(db_path) == []


# ---------------------------------------------------------------------------
# get_totals
# ---------------------------------------------------------------------------


def test_get_totals_is_all_zero_with_no_activity(db_path):
    assert study_log.get_totals() == {
        "cards_studied": 0, "reviews": 0, "quiz_answered": 0, "quiz_correct": 0,
    }


def test_get_totals_counts_reviews_quiz_answers_and_distinct_cards(db_path, card_ids):
    study_log.log_review(card_ids[0], "easy")
    study_log.log_review(card_ids[0], "medium")
    study_log.log_quiz_answers([(card_ids[0], True), (card_ids[1], True), (card_ids[2], False)])

    assert study_log.get_totals() == {
        "cards_studied": 3, "reviews": 2, "quiz_answered": 3, "quiz_correct": 2,
    }


def test_get_totals_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to read study totals"):
        study_log.get_totals()


def test_get_totals_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        study_log.get_totals()


# ---------------------------------------------------------------------------
# get_study_dates
# ---------------------------------------------------------------------------


def test_get_study_dates_is_empty_with_no_activity(db_path):
    assert study_log.get_study_dates() == []


def test_get_study_dates_lists_each_day_once_newest_first(db_path, card_ids):
    study_log.log_review(card_ids[0], "easy", "2026-11-01T08:00:00")
    study_log.log_review(card_ids[1], "easy", "2026-11-03T23:59:00")
    study_log.log_review(card_ids[2], "easy", "2026-11-03T00:01:00")

    assert study_log.get_study_dates() == ["2026-11-03", "2026-11-01"]


def test_get_study_dates_raises_runtime_error_when_table_missing(empty_db):
    with pytest.raises(RuntimeError, match="Failed to read study dates"):
        study_log.get_study_dates()


def test_get_study_dates_raises_runtime_error_when_db_unopenable(unopenable_db):
    with pytest.raises(RuntimeError, match="Could not open database"):
        study_log.get_study_dates()


def test_study_log_rejects_unknown_activity_at_the_database_level(db_path, card_ids):
    conn = sqlite3.connect(db_path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO study_log (card_id, activity, studied_at) "
            "VALUES (?, 'cheating', '2026-11-02T00:00:00')",
            (card_ids[0],),
        )
    conn.close()
