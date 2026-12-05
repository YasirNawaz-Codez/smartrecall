"""Progress service: turn the study log into the numbers on the dashboard."""

from datetime import date, timedelta
from typing import Optional

from backend.models import study_log


def calculate_streak(study_dates: list[str], today: date) -> int:
    """Return the current study streak in days.

    The streak is the number of consecutive days with study activity ending
    today. If the user has not studied yet today, a streak that ended
    yesterday is still alive, so it is not lost before the day is over.
    Entries that are not valid "YYYY-MM-DD" dates are ignored.
    """
    studied_days = set()
    for value in study_dates:
        try:
            studied_days.add(date.fromisoformat(value))
        except (TypeError, ValueError):
            continue

    if today in studied_days:
        day = today
    elif today - timedelta(days=1) in studied_days:
        day = today - timedelta(days=1)
    else:
        return 0

    streak = 0
    while day in studied_days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def get_dashboard_stats(today: Optional[date] = None) -> dict:
    """Return the progress numbers shown on the dashboard.

    The dict has:
        cards_studied: distinct cards the user has studied or been quizzed on
        reviews: spaced-repetition ratings given
        quiz_answered: quiz questions answered
        quiz_correct: quiz questions answered correctly
        quiz_accuracy: percent correct to one decimal, or None before any quiz
        streak_days: the current daily study streak

    Raises:
        RuntimeError: If the database operation fails.
    """
    totals = study_log.get_totals()
    answered = totals["quiz_answered"]
    accuracy = round(100 * totals["quiz_correct"] / answered, 1) if answered else None
    streak = calculate_streak(
        study_log.get_study_dates(), today if today is not None else date.today()
    )
    return {
        "cards_studied": totals["cards_studied"],
        "reviews": totals["reviews"],
        "quiz_answered": answered,
        "quiz_correct": totals["quiz_correct"],
        "quiz_accuracy": accuracy,
        "streak_days": streak,
    }
