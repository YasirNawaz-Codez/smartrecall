"""Route for the progress dashboard.

    GET /dashboard    cards studied, quiz accuracy and the daily study streak
"""

import logging

from flask import Blueprint, render_template

from backend.services import progress_service

logger = logging.getLogger(__name__)

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/dashboard", methods=["GET"])
def dashboard():
    """Show the user's study progress.

    The template receives one variable, ``stats``, a dict with:
        cards_studied, reviews, quiz_answered, quiz_correct,
        quiz_accuracy (percent, or None before any quiz), streak_days
    """
    try:
        stats = progress_service.get_dashboard_stats()
    except RuntimeError as exc:
        logger.exception("Could not load dashboard stats")
        return render_template("dashboard.html", stats=None, error=str(exc)), 500
    return render_template("dashboard.html", stats=stats)
