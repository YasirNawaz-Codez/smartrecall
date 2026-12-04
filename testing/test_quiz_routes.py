"""Route tests for quiz mode, short-answer practice and the deck library.
Gemini is mocked everywhere; each test uses a temporary database."""

import json

import pytest

from conftest import query_rows
from backend.models import card as card_model
from backend.models import deck as deck_model

_QUIZ = [
    {"question_type": "multiple_choice", "question": "Which makes ATP?",
     "options": ["Nucleus", "Mitochondria", "Ribosome", "Golgi"], "answer": "Mitochondria"},
    {"question_type": "true_false", "question": "The sun is a star.", "answer": "True"},
    {"question_type": "fill_in_blank", "question": "Water boils at ____ C.", "answer": "100"},
]


@pytest.fixture
def quiz_deck(db_path):
    deck_id = deck_model.create_deck("Bio quiz")
    card_model.save_cards(deck_id, _QUIZ)
    return deck_id


def _ids(deck_id):
    return {c["question_type"]: c["id"] for c in card_model.get_cards(deck_id)}


def test_home_lists_saved_decks(client, quiz_deck):
    html = client.get("/").get_data(as_text=True)

    assert "Your decks" in html and "Bio quiz" in html and f"/deck/{quiz_deck}" in html


def test_home_without_decks_has_no_library(client, db_path):
    assert "Your decks" not in client.get("/").get_data(as_text=True)


def test_home_survives_database_failure(client, mocker):
    mocker.patch("backend.models.deck.list_decks", side_effect=RuntimeError("db down"))

    assert client.get("/").status_code == 200


def test_generate_quiz_mode_saves_typed_cards(client, db_path, mocker):
    gen = mocker.patch("backend.services.ai_service.generate_quiz", return_value=_QUIZ)
    flash = mocker.patch("backend.services.ai_service.generate_flashcards")

    response = client.post("/generate", data={"text": "notes", "mode": "quiz"})

    assert response.status_code == 200
    gen.assert_called_once_with("notes")
    flash.assert_not_called()
    html = response.get_data(as_text=True)
    assert "Take the quiz (3)" in html and "Mitochondria" in html
    assert query_rows(db_path, "SELECT COUNT(*) FROM cards") == [(3,)]


def test_generate_unknown_mode_is_rejected(client, db_path):
    response = client.post("/generate", data={"text": "notes", "mode": "bogus"})

    assert response.status_code == 400
    assert "Unknown mode" in response.get_data(as_text=True)


def test_plain_deck_has_no_quiz_link(client, db_path, mocker):
    mocker.patch(
        "backend.services.ai_service.generate_flashcards",
        return_value=[{"question": "Q", "answer": "A"}],
    )

    html = client.post("/generate", data={"text": "notes"}).get_data(as_text=True)

    assert "Take the quiz" not in html and "Short-answer practice" in html


def test_quiz_page_renders_every_question_type(client, quiz_deck):
    html = client.get(f"/deck/{quiz_deck}/quiz").get_data(as_text=True)

    assert 'type="radio"' in html and "Ribosome" in html
    assert 'value="True"' in html and 'type="text"' in html
    assert "Submit answers" in html


def test_quiz_page_for_flashcard_deck_explains(client, db_path):
    deck_id = deck_model.create_deck("Flash")
    card_model.save_cards(deck_id, [{"question": "Q", "answer": "A"}])

    html = client.get(f"/deck/{deck_id}/quiz").get_data(as_text=True)

    assert "no quiz questions" in html


def test_submit_quiz_shows_score_and_review(client, quiz_deck, db_path):
    ids = _ids(quiz_deck)

    response = client.post(
        f"/deck/{quiz_deck}/quiz",
        data={f"q_{ids['multiple_choice']}": "Mitochondria", f"q_{ids['true_false']}": "False",
              "q_abc": "ignored", "other": "ignored"},
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "You scored 1 / 3 (33%)" in html
    assert "Correct answer: 100" in html and "(no answer)" in html
    assert query_rows(db_path, "SELECT COUNT(*) FROM study_log") == [(3,)]


def test_submit_quiz_without_quiz_questions_returns_400(client, db_path):
    deck_id = deck_model.create_deck("Flash")
    card_model.save_cards(deck_id, [{"question": "Q", "answer": "A"}])

    response = client.post(f"/deck/{deck_id}/quiz", data={})

    assert response.status_code == 400 and "no quiz questions" in response.get_data(as_text=True)


def test_submit_quiz_database_error_returns_500(client, quiz_deck, mocker):
    mocker.patch("backend.services.quiz_service.score_quiz", side_effect=RuntimeError("db down"))

    response = client.post(f"/deck/{quiz_deck}/quiz", data={})

    assert response.status_code == 500 and "db down" in response.get_data(as_text=True)


@pytest.mark.parametrize("path", ["/deck/999/quiz", "/deck/999/short-answer"])
def test_missing_deck_pages_return_404(client, db_path, path):
    assert client.get(path).status_code == 404
    assert client.post("/deck/999/quiz", data={}).status_code == 404
    assert client.post("/deck/999/grade", json={"card_id": 1, "answer": "x"}).status_code == 404


def test_short_answer_page_lists_questions(client, quiz_deck):
    html = client.get(f"/deck/{quiz_deck}/short-answer").get_data(as_text=True)

    assert "Check answer" in html and "Which makes ATP?" in html


def test_short_answer_page_empty_deck(client, db_path):
    deck_id = deck_model.create_deck("Empty")

    assert "no questions yet" in client.get(f"/deck/{deck_id}/short-answer").get_data(as_text=True)


def test_grade_returns_json_result(client, quiz_deck, mocker):
    card_id = _ids(quiz_deck)["fill_in_blank"]
    mocker.patch(
        "backend.services.ai_service.grade_short_answer",
        return_value={"correct": True, "feedback": "Yes."},
    )

    response = client.post(f"/deck/{quiz_deck}/grade", json={"card_id": card_id, "answer": "100"})

    assert response.status_code == 200
    assert response.get_json() == {"correct": True, "feedback": "Yes.", "reference_answer": "100"}


@pytest.mark.parametrize(
    "payload",
    [None, [1, 2], {"answer": "x"}, {"card_id": "1", "answer": "x"}, {"card_id": True, "answer": "x"}],
)
def test_grade_bad_payload_returns_400(client, quiz_deck, payload):
    response = client.post(f"/deck/{quiz_deck}/grade", data=json.dumps(payload),
                           content_type="application/json")

    assert response.status_code == 400 and "error" in response.get_json()


def test_grade_blank_answer_returns_400(client, quiz_deck):
    card_id = _ids(quiz_deck)["true_false"]

    response = client.post(f"/deck/{quiz_deck}/grade", json={"card_id": card_id, "answer": "  "})

    assert response.status_code == 400


def test_grade_card_from_other_deck_returns_400(client, quiz_deck):
    other = deck_model.create_deck("Other")
    card_model.save_cards(other, [{"question": "Q", "answer": "A"}])
    other_card = card_model.get_cards(other)[0]["id"]

    response = client.post(f"/deck/{quiz_deck}/grade", json={"card_id": other_card, "answer": "x"})

    assert response.status_code == 400


def test_grade_gemini_failure_returns_502_json(client, quiz_deck, mocker):
    card_id = _ids(quiz_deck)["true_false"]
    mocker.patch(
        "backend.services.ai_service.grade_short_answer",
        side_effect=RuntimeError("Gemini API call failed: 503"),
    )

    response = client.post(f"/deck/{quiz_deck}/grade", json={"card_id": card_id, "answer": "True"})

    assert response.status_code == 502 and "503" in response.get_json()["error"]


def test_grade_unexpected_error_returns_friendly_json(client, quiz_deck, mocker):
    card_id = _ids(quiz_deck)["true_false"]
    mocker.patch("backend.services.quiz_service.grade_card_answer", side_effect=KeyError("boom"))

    response = client.post(f"/deck/{quiz_deck}/grade", json={"card_id": card_id, "answer": "True"})

    assert response.status_code == 500 and "unexpected" in response.get_json()["error"]
