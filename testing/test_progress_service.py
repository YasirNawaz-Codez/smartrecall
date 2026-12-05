"""Tests for backend/services/progress_service.py."""

from datetime import date

import pytest

from backend.models import card, deck, study_log
from backend.services import progress_service as progress

TODAY = date(2026, 11, 29)


# ---------------------------------------------------------------------------
# calculate_streak (pure)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "dates, expected",
    [
        ([], 0),
        (["2026-11-29"], 1),
        (["2026-11-29", "2026-11-28", "2026-11-27"], 3),
        (["2026-11-28", "2026-11-27"], 2),  # not studied yet today: streak still alive
        (["2026-11-29", "2026-11-28", "2026-11-26"], 2),  # a gap ends the streak
        (["2026-11-27"], 0),  # last studied two days ago: streak is lost
        (["2026-11-26", "2026-11-25"], 0),
        (["2026-12-01"], 0),  # a date in the future does not count
    ],
)
def test_calculate_streak(dates, expected):
    assert progress.calculate_streak(dates, TODAY) == expected


def test_calculate_streak_ignores_unreadable_dates_and_duplicates():
    dates = ["2026-11-29", "garbage", None, "2026-11-28", "2026-11-28"]

    assert progress.calculate_streak(dates, TODAY) == 2


def test_calculate_streak_crosses_month_and_year_boundaries():
    assert progress.calculate_streak(["2027-01-01", "2026-12-31", "2026-12-30"], date(2027, 1, 1)) == 3


# ---------------------------------------------------------------------------
# get_dashboard_stats (temporary database)
# ---------------------------------------------------------------------------


@pytest.fixture
def card_ids(db_path):
    deck_id = deck.create_deck("Biology")
    card.save_cards(deck_id, [{"question": f"Q{n}", "answer": f"A{n}"} for n in (1, 2, 3)])
    return [c["id"] for c in card.get_cards(deck_id)]


def test_stats_are_zero_with_no_study_activity(db_path):
    assert progress.get_dashboard_stats(TODAY) == {
        "cards_studied": 0,
        "reviews": 0,
        "quiz_answered": 0,
        "quiz_correct": 0,
        "quiz_accuracy": None,
        "streak_days": 0,
    }


def test_stats_reflect_studying_and_quizzing(card_ids):
    study_log.log_review(card_ids[0], "easy", "2026-11-28T10:00:00")
    study_log.log_review(card_ids[1], "hard", "2026-11-29T10:00:00")
    study_log.log_quiz_answers(
        [(card_ids[0], True), (card_ids[1], True), (card_ids[2], False)],
        "2026-11-29T11:00:00",
    )

    stats = progress.get_dashboard_stats(TODAY)

    assert stats == {
        "cards_studied": 3,
        "reviews": 2,
        "quiz_answered": 3,
        "quiz_correct": 2,
        "quiz_accuracy": 66.7,
        "streak_days": 2,
    }


def test_accuracy_is_none_when_only_reviews_exist(card_ids):
    study_log.log_review(card_ids[0], "easy", "2026-11-29T10:00:00")

    stats = progress.get_dashboard_stats(TODAY)

    assert stats["quiz_accuracy"] is None
    assert stats["reviews"] == 1


def test_perfect_and_zero_accuracy(card_ids):
    study_log.log_quiz_answers([(card_ids[0], False)], "2026-11-29T11:00:00")
    assert progress.get_dashboard_stats(TODAY)["quiz_accuracy"] == 0.0

    study_log.log_quiz_answers([(card_ids[0], True)], "2026-11-29T12:00:00")
    study_log.log_quiz_answers([(card_ids[0], True)], "2026-11-29T12:30:00")
    study_log.log_quiz_answers([(card_ids[0], True)], "2026-11-29T12:45:00")
    assert progress.get_dashboard_stats(TODAY)["quiz_accuracy"] == 75.0


def test_stats_default_to_todays_date(card_ids):
    study_log.log_review(card_ids[0], "easy")

    assert progress.get_dashboard_stats()["streak_days"] == 1


def test_stats_raise_runtime_error_when_database_is_unavailable(empty_db):
    with pytest.raises(RuntimeError, match="Failed to read study totals"):
        progress.get_dashboard_stats(TODAY)
