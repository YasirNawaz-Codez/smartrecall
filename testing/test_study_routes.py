"""Route tests for spaced repetition: rating a card and the due-first flip page."""

from datetime import date, timedelta

from backend.models import card as card_model
from backend.models import deck as deck_model
from conftest import query_rows


def _deck_with_cards(count=2):
    deck_id = deck_model.create_deck("Study deck")
    card_model.save_cards(
        deck_id, [{"question": f"Q{i}", "answer": f"A{i}"} for i in range(1, count + 1)]
    )
    return deck_id, card_model.get_cards(deck_id)


def test_rate_card_saves_rating_and_logs_review(client, db_path):
    _, cards = _deck_with_cards()
    response = client.post(f"/card/{cards[0]['id']}/rate", json={"rating": "easy"})

    assert response.status_code == 200
    body = response.get_json()
    assert body["difficulty"] == "easy"
    assert body["next_review_date"] == (date.today() + timedelta(days=4)).isoformat()
    assert query_rows(
        db_path, "SELECT difficulty, next_review_date FROM cards WHERE id = ?", (cards[0]["id"],)
    ) == [("easy", body["next_review_date"])]
    assert query_rows(db_path, "SELECT COUNT(*) FROM study_log WHERE activity = 'review'") == [(1,)]


def test_rate_card_intervals(client):
    _, cards = _deck_with_cards(3)
    expected = {"hard": 1, "medium": 2, "easy": 4}
    for card, (rating, days) in zip(cards, expected.items()):
        body = client.post(f"/card/{card['id']}/rate", json={"rating": rating}).get_json()
        assert body["next_review_date"] == (date.today() + timedelta(days=days)).isoformat()


def test_rate_card_rejects_bad_rating_and_bad_body(client, db_path):
    _, cards = _deck_with_cards()
    card_id = cards[0]["id"]
    assert client.post(f"/card/{card_id}/rate", json={"rating": "perfect"}).status_code == 400
    assert client.post(f"/card/{card_id}/rate", json={}).status_code == 400
    assert client.post(f"/card/{card_id}/rate", data="not json").status_code == 400
    assert client.post(f"/card/{card_id}/rate", json=["easy"]).status_code == 400
    assert query_rows(db_path, "SELECT COUNT(*) FROM study_log") == [(0,)]


def test_rate_missing_card_is_404(client):
    response = client.post("/card/999/rate", json={"rating": "easy"})
    assert response.status_code == 404
    assert "does not exist" in response.get_json()["error"]


def test_rate_card_database_failure_is_500_json(client, empty_db):
    response = client.post("/card/1/rate", json={"rating": "easy"})
    assert response.status_code == 500
    assert "error" in response.get_json()


def test_flip_page_has_card_ids_rating_buttons_and_due_count(client):
    deck_id, cards = _deck_with_cards()
    html = client.get(f"/deck/{deck_id}/study").get_data(as_text=True)

    assert f'data-card-id="{cards[0]["id"]}"' in html
    for rating in ("hard", "medium", "easy"):
        assert f'data-rating="{rating}"' in html
    assert "2 of 2 cards due today" in html


def test_flip_page_shows_due_cards_before_rated_ones(client):
    deck_id, cards = _deck_with_cards(2)
    client.post(f"/card/{cards[0]['id']}/rate", json={"rating": "easy"})  # not due for 4 days

    html = client.get(f"/deck/{deck_id}/study").get_data(as_text=True)

    assert html.index("Q2") < html.index("Q1")
    assert "1 of 2 cards due today" in html
