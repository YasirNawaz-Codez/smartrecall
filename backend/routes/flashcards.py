"""Routes for the core flow: paste text -> generate flashcards -> view deck."""

import logging

from flask import Blueprint, abort, render_template, request

from backend.models import card as card_model
from backend.models import deck as deck_model
from backend.services import ai_service, spaced_repetition

logger = logging.getLogger(__name__)

flashcards_bp = Blueprint("flashcards", __name__)


@flashcards_bp.route("/", methods=["GET"])
def index():
    """Render the paste-text form, with the list of saved decks below it."""
    try:
        decks = deck_model.list_decks()
    except RuntimeError:
        logger.exception("Could not list saved decks")
        decks = []
    return render_template("index.html", decks=decks)


@flashcards_bp.route("/generate", methods=["POST"])
def generate():
    """Read pasted text, generate flashcards (or a quiz), save them, show the deck.

    The form field "mode" is "flashcards" (the default) or "quiz". On any error (bad input, Gemini failure, or database failure), the
    user is sent back to the form with an error message instead of a
    stack trace.
    """
    text = request.form.get("text", "")
    mode = request.form.get("mode", "flashcards")

    try:
        if mode == "quiz":
            cards_data = ai_service.generate_quiz(text)
        elif mode == "flashcards":
            cards_data = ai_service.generate_flashcards(text)
        else:
            raise ValueError(f"Unknown mode: {mode!r}.")
        deck_id = deck_model.create_deck(_make_deck_name(text))
        card_model.save_cards(deck_id, cards_data)
        deck = deck_model.get_deck(deck_id)
        cards = card_model.get_cards(deck_id)
    except (ValueError, RuntimeError) as exc:
        return render_template("index.html", error=str(exc)), 400
    except Exception:  # last resort: never show a raw 500 page to the user
        logger.exception("Unexpected error while generating flashcards")
        return render_template(
            "index.html",
            error="Something unexpected went wrong. Please try again.",
        ), 500

    return render_template(
        "deck.html", deck=deck, cards=cards, quiz_count=_count_quiz_cards(cards)
    )


@flashcards_bp.route("/deck/<int:deck_id>", methods=["GET"])
def view_deck(deck_id: int):
    """Show a saved deck with all of its cards."""
    deck = deck_model.get_deck(deck_id)
    if deck is None:
        abort(404)
    cards = card_model.get_cards(deck_id)
    return render_template(
        "deck.html", deck=deck, cards=cards, quiz_count=_count_quiz_cards(cards)
    )


@flashcards_bp.route("/deck/<int:deck_id>/study", methods=["GET"])
def study_flip(deck_id: int):
    """Flip-card study mode: one card at a time, question first, due cards first."""
    deck = deck_model.get_deck(deck_id)
    if deck is None:
        abort(404)
    cards = spaced_repetition.get_study_queue(deck_id)
    return render_template(
        "study_flip.html",
        deck=deck,
        cards=cards,
        due_count=sum(1 for card in cards if card["is_due"]),
    )


def _count_quiz_cards(cards: list[dict]) -> int:
    """How many of the cards are quiz questions (not plain flashcards)."""
    return sum(1 for card in cards if card["question_type"] != "flashcard")


def _make_deck_name(text: str) -> str:
    """Build a short deck name from the first few words of the pasted text."""
    words = text.strip().split()
    snippet = " ".join(words[:6])
    if not snippet:
        return "Untitled Deck"
    return snippet if len(words) <= 6 else snippet + "..."
