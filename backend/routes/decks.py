"""Routes for working with a saved deck: quiz mode and short-answer practice.

    GET  /deck/<id>/quiz           the quiz (multiple choice, true/false, fill in the blank)
    POST /deck/<id>/quiz           score the submitted quiz and show the results
    GET  /deck/<id>/short-answer   type your own answer to each question
    POST /deck/<id>/grade          JSON: Gemini grades one typed answer
"""

import logging

from flask import Blueprint, abort, jsonify, render_template, request

from backend.models import card as card_model
from backend.models import deck as deck_model
from backend.services import quiz_service

logger = logging.getLogger(__name__)

decks_bp = Blueprint("decks", __name__)


def _deck_or_404(deck_id: int) -> dict:
    """Return the deck, or stop with a 404 page if it does not exist."""
    deck = deck_model.get_deck(deck_id)
    if deck is None:
        abort(404)
    return deck


def _submitted_answers() -> dict:
    """Read the quiz form: fields named q_<card id> become {card id: answer}."""
    answers = {}
    for name, value in request.form.items():
        if name.startswith("q_") and name[2:].isdigit():
            answers[int(name[2:])] = value
    return answers


@decks_bp.route("/deck/<int:deck_id>/quiz", methods=["GET"])
def quiz(deck_id: int):
    """Show the deck's quiz questions as a form."""
    deck = _deck_or_404(deck_id)
    questions = quiz_service.get_quiz_cards(deck_id)
    return render_template("study_quiz.html", deck=deck, questions=questions, results=None)


@decks_bp.route("/deck/<int:deck_id>/quiz", methods=["POST"])
def submit_quiz(deck_id: int):
    """Score the submitted answers and show the score with a review."""
    deck = _deck_or_404(deck_id)
    try:
        outcome = quiz_service.score_quiz(deck_id, _submitted_answers())
    except ValueError as exc:
        return render_template(
            "study_quiz.html", deck=deck, questions=[], results=None, error=str(exc)
        ), 400
    except RuntimeError as exc:
        logger.exception("Could not score quiz for deck %s", deck_id)
        return render_template(
            "study_quiz.html", deck=deck, questions=[], results=None, error=str(exc)
        ), 500
    return render_template("study_quiz.html", deck=deck, questions=[], results=outcome)


@decks_bp.route("/deck/<int:deck_id>/short-answer", methods=["GET"])
def short_answer(deck_id: int):
    """Short-answer practice: type an answer to each question, Gemini grades it."""
    deck = _deck_or_404(deck_id)
    return render_template(
        "short_answer.html", deck=deck, cards=card_model.get_cards(deck_id)
    )


@decks_bp.route("/deck/<int:deck_id>/grade", methods=["POST"])
def grade(deck_id: int):
    """Grade one typed answer. Expects JSON {"card_id": int, "answer": str}."""
    _deck_or_404(deck_id)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send JSON with card_id and answer."), 400
    card_id = payload.get("card_id")
    if not isinstance(card_id, int) or isinstance(card_id, bool):
        return jsonify(error="card_id must be an integer."), 400

    try:
        result = quiz_service.grade_card_answer(deck_id, card_id, payload.get("answer", ""))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except RuntimeError as exc:
        logger.warning("Grading failed for card %s: %s", card_id, exc)
        return jsonify(error=str(exc)), 502
    except Exception:  # never return an HTML error page to the page's JavaScript
        logger.exception("Unexpected error while grading card %s", card_id)
        return jsonify(error="Something unexpected went wrong. Please try again."), 500
    return jsonify(result)
