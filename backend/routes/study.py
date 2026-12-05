"""Route for spaced repetition: rate a card Easy, Medium or Hard.

    POST /card/<id>/rate    JSON {"rating": "easy" | "medium" | "hard"}

The flip study page calls this after the user flips a card. The response says
when the card will come back, e.g. {"card_id", "difficulty", "next_review_date"}.
"""

import logging

from flask import Blueprint, jsonify, request

from backend.models import card as card_model
from backend.services import spaced_repetition

logger = logging.getLogger(__name__)

study_bp = Blueprint("study", __name__)


@study_bp.route("/card/<int:card_id>/rate", methods=["POST"])
def rate(card_id: int):
    """Save a recall rating for one card and schedule its next review."""
    payload = request.get_json(silent=True)
    rating = payload.get("rating") if isinstance(payload, dict) else None

    try:
        if card_model.get_card(card_id) is None:
            return jsonify(error=f"Card {card_id} does not exist."), 404
        result = spaced_repetition.rate_card(card_id, rating)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except RuntimeError as exc:
        logger.exception("Could not save rating for card %s", card_id)
        return jsonify(error=str(exc)), 500
    return jsonify(result)
