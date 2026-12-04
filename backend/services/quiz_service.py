"""Quiz scoring and AI-graded short answers.

Quiz questions are cards whose question_type is multiple_choice, true_false
or fill_in_blank. Scoring is plain Python (no AI call), so it is instant and
free. Every scored answer is written to the study log, which feeds the
progress dashboard. Typed short answers are graded by Gemini through
ai_service.grade_short_answer.
"""

import re
from typing import Optional

from backend.models import card as card_model
from backend.models import study_log
from backend.services import ai_service

QUIZ_TYPES = ("multiple_choice", "true_false", "fill_in_blank")

_EDGE_PUNCTUATION = " \t\r\n.,;:!?\"'()[]"
_LEADING_ARTICLE = re.compile(r"^(the|a|an)\s+")


def normalize_answer(value: Optional[str]) -> str:
    """Make two answers comparable: lower case, one space between words,
    no surrounding punctuation, and no leading "the", "a" or "an"."""
    if not isinstance(value, str):
        return ""
    text = " ".join(value.casefold().split()).strip(_EDGE_PUNCTUATION)
    return _LEADING_ARTICLE.sub("", text)


def is_correct(card: dict, user_answer: Optional[str]) -> bool:
    """Return True if user_answer is correct for a quiz card.

    Multiple choice and true/false must match the stored answer exactly
    (ignoring case and spacing). Fill-in-the-blank ignores case, extra
    spaces, edge punctuation and a leading "the", "a" or "an". A blank
    answer is always wrong.

    Raises:
        ValueError: If the card is not one of the quiz types.
    """
    question_type = card.get("question_type")
    if question_type not in QUIZ_TYPES:
        raise ValueError(f"Cannot score a {question_type!r} card as a quiz question.")
    given = normalize_answer(user_answer)
    if not given:
        return False
    return given == normalize_answer(card.get("answer"))


def get_quiz_cards(deck_id: int) -> list[dict]:
    """Return the deck's quiz-type cards, in order (empty if there are none).

    Raises:
        ValueError: If deck_id is not an integer.
        RuntimeError: If the database operation fails.
    """
    return [c for c in card_model.get_cards(deck_id) if c["question_type"] in QUIZ_TYPES]


def score_quiz(deck_id: int, answers: dict) -> dict:
    """Score a submitted quiz and record every answer in the study log.

    Args:
        deck_id: The deck being quizzed.
        answers: {card_id: answer text}. Questions with no entry count as wrong.

    Returns:
        {"deck_id", "total", "correct", "percent", "results"} where results is
        a list of {"card", "user_answer", "correct"} in question order.

    Raises:
        ValueError: If the deck has no quiz questions.
        RuntimeError: If the database operation fails.
    """
    cards = get_quiz_cards(deck_id)
    if not cards:
        raise ValueError("This deck has no quiz questions.")

    results = []
    for card in cards:
        given = answers.get(card["id"], "")
        results.append(
            {"card": card, "user_answer": given, "correct": is_correct(card, given)}
        )

    study_log.log_quiz_answers([(r["card"]["id"], r["correct"]) for r in results])

    correct = sum(1 for r in results if r["correct"])
    return {
        "deck_id": deck_id,
        "total": len(results),
        "correct": correct,
        "percent": round(100 * correct / len(results)),
        "results": results,
    }


def grade_card_answer(deck_id: int, card_id: int, user_answer: str) -> dict:
    """Have Gemini grade a typed answer to one card, and log the result.

    Returns:
        {"correct": bool, "feedback": str, "reference_answer": str}

    Raises:
        ValueError: If the card is not in the deck or the answer is unusable.
        RuntimeError: If the Gemini call or the database fails.
    """
    card = card_model.get_card(card_id)
    if card is None or card["deck_id"] != deck_id:
        raise ValueError("That question is not in this deck.")

    result = ai_service.grade_short_answer(card["question"], card["answer"], user_answer)
    study_log.log_quiz_answers([(card_id, result["correct"])])
    return {
        "correct": result["correct"],
        "feedback": result["feedback"],
        "reference_answer": card["answer"],
    }
