"""Route tests for the progress dashboard."""

from backend.models import card as card_model
from backend.models import deck as deck_model
from backend.models import study_log


def _card_id():
    deck_id = deck_model.create_deck("D")
    card_model.save_cards(deck_id, [{"question": "q", "answer": "a"}])
    return card_model.get_cards(deck_id)[0]["id"]


def test_dashboard_empty_state(client):
    response = client.get("/dashboard")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Your progress" in html
    assert 'id="stat-cards">0<' in html
    assert 'id="stat-streak">0<' in html
    assert "Take a quiz to see your accuracy" in html
    assert "Study a deck today to start a streak" in html


def test_dashboard_reflects_reviews_and_quiz_answers(client):
    card_id = _card_id()
    client.post(f"/card/{card_id}/rate", json={"rating": "medium"})
    study_log.log_quiz_answers([(card_id, True), (card_id, False)])

    html = client.get("/dashboard").get_data(as_text=True)

    assert 'id="stat-cards">1<' in html
    assert 'id="stat-accuracy">50.0%<' in html
    assert 'id="stat-streak">1<' in html
    assert "1 card review rated" in " ".join(html.split())
    assert "1 of 2 quiz answers correct" in " ".join(html.split())


def test_dashboard_database_failure_shows_error(client, empty_db):
    response = client.get("/dashboard")
    assert response.status_code == 500
    assert "Something went wrong" in response.get_data(as_text=True)


def test_nav_links_to_dashboard(client):
    assert 'href="/dashboard"' in client.get("/").get_data(as_text=True)
