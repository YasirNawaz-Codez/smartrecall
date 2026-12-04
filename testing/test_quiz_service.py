"""Tests for backend/services/quiz_service.py. Gemini is mocked; every test
uses the temporary database from conftest.py (db_path)."""

import pytest

from backend.models import card as card_model
from backend.models import deck as deck_model
from backend.services import quiz_service
from conftest import query_rows

_MC = {
    "question_type": "multiple_choice",
    "question": "Which organelle makes ATP?",
    "options": ["Nucleus", "Mitochondria", "Ribosome", "Golgi"],
    "answer": "Mitochondria",
}
_TF = {"question_type": "true_false", "question": "The sun is a star.", "answer": "True"}
_FIB = {"question_type": "fill_in_blank", "question": "Water boils at ____ C.", "answer": "100"}
_FLASH = {"question": "Plain flashcard?", "answer": "Yes"}


@pytest.fixture
def quiz_deck(db_path):
    """A deck with three quiz questions and one plain flashcard."""
    deck_id = deck_model.create_deck("Quiz deck")
    card_model.save_cards(deck_id, [_MC, _TF, _FIB, _FLASH])
    return deck_id


def _ids(deck_id):
    return {c["question_type"]: c["id"] for c in card_model.get_cards(deck_id)}


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("  The   Nucleus. ", "nucleus"),
        ("An apple!", "apple"),
        ("A", "a"),
        ('"Mitochondria"', "mitochondria"),
        ("", ""),
        (None, ""),
        (42, ""),
    ],
)
def test_normalize_answer(raw, expected):
    assert quiz_service.normalize_answer(raw) == expected


def test_is_correct_multiple_choice():
    card = {**_MC, "id": 1}
    assert quiz_service.is_correct(card, "mitochondria") is True
    assert quiz_service.is_correct(card, "Ribosome") is False


def test_is_correct_true_false_ignores_case():
    card = {**_TF, "id": 1}
    assert quiz_service.is_correct(card, "TRUE") is True
    assert quiz_service.is_correct(card, "False") is False


def test_is_correct_fill_in_blank_is_forgiving():
    card = {"id": 1, "question_type": "fill_in_blank", "question": "The ____ is big", "answer": "Mitochondria"}
    assert quiz_service.is_correct(card, "  the mitochondria. ") is True
    assert quiz_service.is_correct(card, "nucleus") is False


@pytest.mark.parametrize("blank", ["", "   ", None])
def test_blank_answer_is_always_wrong(blank):
    assert quiz_service.is_correct({**_TF, "id": 1}, blank) is False


def test_is_correct_rejects_flashcards():
    with pytest.raises(ValueError, match="Cannot score"):
        quiz_service.is_correct({"id": 1, "question_type": "flashcard", "answer": "x"}, "x")


def test_get_quiz_cards_skips_plain_flashcards(quiz_deck):
    cards = quiz_service.get_quiz_cards(quiz_deck)

    assert [c["question_type"] for c in cards] == ["multiple_choice", "true_false", "fill_in_blank"]


def test_score_quiz_scores_and_logs_every_answer(quiz_deck, db_path):
    ids = _ids(quiz_deck)
    answers = {
        ids["multiple_choice"]: "Mitochondria",  # right
        ids["true_false"]: "False",  # wrong
        # fill_in_blank not answered -> wrong
    }

    outcome = quiz_service.score_quiz(quiz_deck, answers)

    assert (outcome["total"], outcome["correct"], outcome["percent"]) == (3, 1, 33)
    assert [r["correct"] for r in outcome["results"]] == [True, False, False]
    assert outcome["results"][2]["user_answer"] == ""
    logged = query_rows(db_path, "SELECT card_id, activity, correct FROM study_log ORDER BY card_id")
    assert logged == [
        (ids["multiple_choice"], "quiz", 1),
        (ids["true_false"], "quiz", 0),
        (ids["fill_in_blank"], "quiz", 0),
    ]


def test_score_quiz_all_correct(quiz_deck):
    ids = _ids(quiz_deck)

    outcome = quiz_service.score_quiz(
        quiz_deck,
        {ids["multiple_choice"]: "Mitochondria", ids["true_false"]: "True", ids["fill_in_blank"]: "100"},
    )

    assert (outcome["correct"], outcome["percent"]) == (3, 100)


def test_score_quiz_ignores_answers_for_unknown_cards(quiz_deck):
    outcome = quiz_service.score_quiz(quiz_deck, {99999: "whatever"})

    assert outcome["correct"] == 0 and outcome["total"] == 3


def test_score_quiz_deck_without_quiz_questions_raises(db_path):
    deck_id = deck_model.create_deck("Flashcards only")
    card_model.save_cards(deck_id, [_FLASH])

    with pytest.raises(ValueError, match="no quiz questions"):
        quiz_service.score_quiz(deck_id, {})


def test_grade_card_answer_returns_result_and_logs(quiz_deck, db_path, mocker):
    card_id = _ids(quiz_deck)["fill_in_blank"]
    grader = mocker.patch(
        "backend.services.ai_service.grade_short_answer",
        return_value={"correct": True, "feedback": "Good."},
    )

    result = quiz_service.grade_card_answer(quiz_deck, card_id, "one hundred")

    assert result == {"correct": True, "feedback": "Good.", "reference_answer": "100"}
    grader.assert_called_once_with("Water boils at ____ C.", "100", "one hundred")
    assert query_rows(db_path, "SELECT card_id, correct FROM study_log") == [(card_id, 1)]


def test_grade_card_answer_card_from_other_deck_raises(quiz_deck, mocker):
    other_deck = deck_model.create_deck("Other")
    card_model.save_cards(other_deck, [_FLASH])
    other_card = card_model.get_cards(other_deck)[0]["id"]
    grader = mocker.patch("backend.services.ai_service.grade_short_answer")

    with pytest.raises(ValueError, match="not in this deck"):
        quiz_service.grade_card_answer(quiz_deck, other_card, "x")
    grader.assert_not_called()


def test_grade_card_answer_missing_card_raises(quiz_deck):
    with pytest.raises(ValueError, match="not in this deck"):
        quiz_service.grade_card_answer(quiz_deck, 424242, "x")


def test_grade_card_answer_gemini_failure_logs_nothing(quiz_deck, db_path, mocker):
    card_id = _ids(quiz_deck)["true_false"]
    mocker.patch(
        "backend.services.ai_service.grade_short_answer",
        side_effect=RuntimeError("Gemini API call failed: boom"),
    )

    with pytest.raises(RuntimeError):
        quiz_service.grade_card_answer(quiz_deck, card_id, "True")
    assert query_rows(db_path, "SELECT * FROM study_log") == []
