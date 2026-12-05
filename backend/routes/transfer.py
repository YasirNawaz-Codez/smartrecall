"""Routes for moving a deck in and out of SmartRecall as a CSV file.

    GET  /deck/<id>/export   download the deck as a CSV file
    POST /decks/import       upload a CSV file (field "file", optional "name")
                             and create a new deck from it
"""

import logging
import os

from flask import Blueprint, Response, abort, redirect, render_template, request, url_for

from backend.models import deck as deck_model
from backend.services import csv_service

logger = logging.getLogger(__name__)

transfer_bp = Blueprint("transfer", __name__)


def _home_with_error(message: str, status: int):
    """Show the home page again with an error message and the saved decks."""
    try:
        decks = deck_model.list_decks()
    except RuntimeError:
        logger.exception("Could not list saved decks")
        decks = []
    return render_template("index.html", error=message, decks=decks), status


def _name_from_filename(filename: str) -> str:
    """Turn 'biology notes.csv' into 'biology notes' for the deck name."""
    stem = os.path.splitext(os.path.basename(filename))[0].strip()
    return stem or "Imported deck"


@transfer_bp.route("/deck/<int:deck_id>/export", methods=["GET"])
def export_deck(deck_id: int):
    """Download a deck as a CSV file (404 if there is no such deck)."""
    try:
        filename, csv_text = csv_service.export_deck_csv(deck_id)
    except ValueError:
        abort(404)
    except RuntimeError as exc:
        logger.exception("Could not export deck %s", deck_id)
        return _home_with_error(str(exc), 500)

    return Response(
        csv_text,
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@transfer_bp.route("/decks/import", methods=["POST"])
def import_deck():
    """Create a new deck from an uploaded CSV file, then open it.

    A bad file sends the user back to the home page with an error message
    and nothing is saved.
    """
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return _home_with_error("Choose a CSV file to import.", 400)

    deck_name = request.form.get("name", "").strip() or _name_from_filename(upload.filename)
    try:
        deck_id = csv_service.import_deck_csv(deck_name, upload.read())
    except ValueError as exc:
        return _home_with_error(str(exc), 400)
    except RuntimeError as exc:
        logger.exception("Could not import CSV")
        return _home_with_error(str(exc), 500)
    return redirect(url_for("flashcards.view_deck", deck_id=deck_id))
