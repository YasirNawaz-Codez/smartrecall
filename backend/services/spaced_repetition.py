"""Simplified spaced repetition: rate recall, schedule the next review.

After studying a card the user rates their recall as easy, medium or hard.
The rating decides how many days pass before the card is due again, and
cards that are due are shown before cards that are not.

The scheduling rules (calculate_next_review, is_due, sort_cards_due_first)
are pure functions with no database access, so they are easy to test.
"""

from datetime import date, datetime, timedelta
from typing import Optional

from backend.models import card as card_model
from backend.models import study_log

RATINGS = card_model.RATINGS

# Days until the next review for each rating. "hard" means tomorrow.
INTERVAL_DAYS = {"easy": 4, "medium": 2, "hard": 1}


def calculate_next_review(rating: str, today: Optional[date] = None) -> date:
    """Return the date a card should next be reviewed.

    Args:
        rating: "easy" (4 days), "medium" (2 days) or "hard" (tomorrow).
        today: The day the card was rated. Defaults to the current date.

    Raises:
        ValueError: If rating is not one of the three ratings.
    """
    if not isinstance(rating, str) or rating not in INTERVAL_DAYS:
        raise ValueError(f"rating must be one of {', '.join(RATINGS)}.")
    start = today if today is not None else date.today()
    return start + timedelta(days=INTERVAL_DAYS[rating])


def _parse_review_date(value: Optional[str]) -> Optional[date]:
    """Return the date in a stored next_review_date, or None if there isn't a usable one."""
    if value is None:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def is_due(next_review_date: Optional[str], today: Optional[date] = None) -> bool:
    """Return True if a card should be studied today.

    A card is due if it has never been reviewed, its review date has
    arrived or passed, or its stored date cannot be read (a bad date should
    never hide a card).
    """
    review_day = _parse_review_date(next_review_date)
    if review_day is None:
        return True
    return review_day <= (today if today is not None else date.today())


def sort_cards_due_first(cards: list[dict], today: Optional[date] = None) -> list[dict]:
    """Return copies of the cards, due cards first, each with an ``is_due`` flag.

    Due cards come first. Among them the most overdue is first; cards that
    were never reviewed count as due today. The cards that are not due yet
    follow, soonest first. Ties are broken by card id, so the order is
    stable. The input list is not changed.
    """
    current_day = today if today is not None else date.today()

    def sort_key(card: dict) -> tuple:
        review_day = _parse_review_date(card.get("next_review_date"))
        if review_day is None or review_day <= current_day:
            return (0, review_day or current_day, card.get("id", 0))
        return (1, review_day, card.get("id", 0))

    ordered = sorted(cards, key=sort_key)
    return [
        {**card, "is_due": is_due(card.get("next_review_date"), current_day)}
        for card in ordered
    ]


def get_study_queue(deck_id: int, today: Optional[date] = None) -> list[dict]:
    """Return a deck's cards in study order: due cards first.

    Raises:
        ValueError: If deck_id is not an integer.
        RuntimeError: If the database operation fails.
    """
    return sort_cards_due_first(card_model.get_cards(deck_id), today)


def rate_card(card_id: int, rating: str, now: Optional[datetime] = None) -> dict:
    """Save the user's recall rating for a card and schedule its next review.

    Updates the card's difficulty and next_review_date, and records the
    review in the study log for the progress dashboard.

    Args:
        card_id: The card that was studied.
        rating: "easy", "medium" or "hard".
        now: The time of the review. Defaults to the current time.

    Returns:
        {"card_id", "difficulty", "next_review_date"} describing the result.

    Raises:
        ValueError: If the rating is invalid or the card does not exist.
        RuntimeError: If the database operation fails.
    """
    if not isinstance(rating, str) or rating.strip().lower() not in RATINGS:
        raise ValueError(f"rating must be one of {', '.join(RATINGS)}.")
    rating = rating.strip().lower()

    moment = now if now is not None else datetime.now()
    next_review = calculate_next_review(rating, moment.date()).isoformat()

    card_model.update_card_review(card_id, rating, next_review)
    study_log.log_review(card_id, rating, moment.isoformat(timespec="seconds"))

    return {"card_id": card_id, "difficulty": rating, "next_review_date": next_review}
