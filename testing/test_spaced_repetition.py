"""Tests for backend/services/spaced_repetition.py.

The scheduling rules are pure functions, tested with fixed dates. rate_card
and get_study_queue touch the database, so they use a temporary one.
"""

from datetime import date, datetime, timedelta

import pytest

from backend.models import card, deck
from backend.services import spaced_repetition as sr
from testing.conftest import query_rows

TODAY = date(2026, 11, 29)


# ---------------------------------------------------------------------------
# calculate_next_review
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rating, expected",
    [
        ("easy", date(2026, 12, 3)),
        ("medium", date(2026, 12, 1)),
        ("hard", date(2026, 11, 30)),
    ],
)
def test_next_review_date_depends_on_rating(rating, expected):
    assert sr.calculate_next_review(rating, TODAY) == expected


def test_next_review_date_crosses_a_year_boundary():
    assert sr.calculate_next_review("easy", date(2026, 12, 30)) == date(2027, 1, 3)


def test_next_review_date_defaults_to_today():
    before = date.today() + timedelta(days=2)
    result = sr.calculate_next_review("medium")
    after = date.today() + timedelta(days=2)

    assert result in (before, after)


@pytest.mark.parametrize("bad_rating", ["Easy", "", None, "impossible", 3, ["easy"]])
def test_next_review_date_rejects_bad_rating(bad_rating):
    with pytest.raises(ValueError, match="rating must be one of"):
        sr.calculate_next_review(bad_rating, TODAY)


# ---------------------------------------------------------------------------
# is_due
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "review_date, expected",
    [
        (None, True),
        ("2026-11-01", True),
        ("2026-11-29", True),
        ("2026-11-30", False),
        ("2027-01-01", False),
        ("2026-11-29T08:00:00", True),
        ("2026-12-01T08:00:00", False),
        ("not a date", True),
        ("", True),
    ],
)
def test_is_due(review_date, expected):
    assert sr.is_due(review_date, TODAY) is expected


def test_is_due_defaults_to_today():
    assert sr.is_due(date.today().isoformat()) is True
    assert sr.is_due((date.today() + timedelta(days=30)).isoformat()) is False


# ---------------------------------------------------------------------------
# sort_cards_due_first
# ---------------------------------------------------------------------------


def _card(card_id, next_review_date=None):
    return {"id": card_id, "question": f"Q{card_id}", "next_review_date": next_review_date}


def test_due_cards_come_before_cards_that_are_not_due():
    cards = [
        _card(1, "2026-12-05"),
        _card(2, "2026-11-20"),
        _card(3, None),
        _card(4, "2026-12-01"),
    ]

    result = sr.sort_cards_due_first(cards, TODAY)

    assert [c["id"] for c in result] == [2, 3, 4, 1]


def test_most_overdue_card_is_first_and_new_cards_count_as_due_today():
    cards = [
        _card(1, None),
        _card(2, "2026-11-29"),
        _card(3, "2026-11-10"),
    ]

    result = sr.sort_cards_due_first(cards, TODAY)

    assert [c["id"] for c in result] == [3, 1, 2]


def test_cards_that_are_not_due_are_ordered_soonest_first():
    cards = [_card(1, "2026-12-09"), _card(2, "2026-12-01"), _card(3, "2026-12-03")]

    result = sr.sort_cards_due_first(cards, TODAY)

    assert [c["id"] for c in result] == [2, 3, 1]


def test_sort_marks_each_card_due_or_not():
    result = sr.sort_cards_due_first([_card(1, "2026-12-05"), _card(2, None)], TODAY)

    assert [(c["id"], c["is_due"]) for c in result] == [(2, True), (1, False)]


def test_sort_breaks_ties_by_card_id():
    cards = [_card(5, "2026-11-20"), _card(2, "2026-11-20"), _card(9, "2026-11-20")]

    assert [c["id"] for c in sr.sort_cards_due_first(cards, TODAY)] == [2, 5, 9]


def test_sort_does_not_change_the_input():
    cards = [_card(2, "2026-12-05"), _card(1, None)]

    sr.sort_cards_due_first(cards, TODAY)

    assert [c["id"] for c in cards] == [2, 1]
    assert "is_due" not in cards[0]


def test_sort_handles_an_empty_list_and_cards_without_ids():
    assert sr.sort_cards_due_first([], TODAY) == []
    result = sr.sort_cards_due_first([{"question": "no id"}], TODAY)
    assert result[0]["is_due"] is True


def test_sort_defaults_to_today():
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    result = sr.sort_cards_due_first([_card(1, tomorrow), _card(2, None)])

    assert [c["id"] for c in result] == [2, 1]


# ---------------------------------------------------------------------------
# get_study_queue and rate_card (temporary database)
# ---------------------------------------------------------------------------


@pytest.fixture
def three_cards(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, [{"question": f"Q{n}", "answer": f"A{n}"} for n in (1, 2, 3)])
    return deck_id


def test_study_queue_puts_due_cards_first(three_cards):
    card.update_card_review(1, "easy", "2026-12-03")
    card.update_card_review(2, "hard", "2026-11-20")

    queue = sr.get_study_queue(three_cards, TODAY)

    assert [(c["id"], c["is_due"]) for c in queue] == [(2, True), (3, True), (1, False)]


def test_study_queue_is_empty_for_unknown_deck(db_path):
    assert sr.get_study_queue(404, TODAY) == []


def test_study_queue_rejects_non_integer_deck_id(db_path):
    with pytest.raises(ValueError, match="deck_id must be an integer"):
        sr.get_study_queue("1", TODAY)


def test_rate_card_updates_the_card_and_logs_the_review(three_cards, db_path):
    result = sr.rate_card(1, "easy", datetime(2026, 11, 29, 15, 30))

    assert result == {"card_id": 1, "difficulty": "easy", "next_review_date": "2026-12-03"}
    saved = card.get_card(1)
    assert saved["difficulty"] == "easy"
    assert saved["next_review_date"] == "2026-12-03"
    assert query_rows(
        db_path, "SELECT card_id, activity, rating, studied_at FROM study_log"
    ) == [(1, "review", "easy", "2026-11-29T15:30:00")]


def test_rate_card_ignores_case_and_spaces_in_the_rating(three_cards):
    result = sr.rate_card(2, "  Hard ", datetime(2026, 11, 29, 9, 0))

    assert result["difficulty"] == "hard"
    assert result["next_review_date"] == "2026-11-30"


def test_rate_card_defaults_to_the_current_time(three_cards):
    before = date.today() + timedelta(days=2)
    result = sr.rate_card(3, "medium")
    after = date.today() + timedelta(days=2)

    assert result["next_review_date"] in (before.isoformat(), after.isoformat())


def test_a_rated_card_moves_behind_the_cards_still_due(three_cards):
    sr.rate_card(1, "easy", datetime(2026, 11, 29, 9, 0))

    queue = sr.get_study_queue(three_cards, TODAY)

    assert [c["id"] for c in queue] == [2, 3, 1]


@pytest.mark.parametrize("bad_rating", ["", "great", None, 5, ["easy"]])
def test_rate_card_rejects_bad_rating(three_cards, db_path, bad_rating):
    with pytest.raises(ValueError, match="rating must be one of"):
        sr.rate_card(1, bad_rating)

    assert card.get_card(1)["next_review_date"] is None
    assert query_rows(db_path, "SELECT COUNT(*) FROM study_log") == [(0,)]


def test_rate_card_rejects_unknown_card_without_logging(three_cards, db_path):
    with pytest.raises(ValueError, match="Card 99 does not exist"):
        sr.rate_card(99, "easy")

    assert query_rows(db_path, "SELECT COUNT(*) FROM study_log") == [(0,)]
