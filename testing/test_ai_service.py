"""Tests for backend/services/ai_service.py. The real Gemini API is never
called here -- client.models.generate_content() is mocked in every test."""

from unittest.mock import MagicMock, patch

import pytest

from backend.services import ai_service


@pytest.fixture(autouse=True)
def fake_api_key(monkeypatch):
    """Ensure GEMINI_API_KEY is always set during tests."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")


def _mock_client_with_response(text: str) -> MagicMock:
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.text = text
    mock_client.models.generate_content.return_value = mock_response
    return mock_client


@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_valid_response(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response(
        '[{"question": "What is 2+2?", "answer": "4"}, '
        '{"question": "Capital of France?", "answer": "Paris"}]'
    )

    result = ai_service.generate_flashcards("Some notes about math and geography.")

    assert len(result) == 2
    assert result[0] == {"question": "What is 2+2?", "answer": "4"}


@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_strips_markdown_fences(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response(
        '```json\n[{"question": "Q1", "answer": "A1"}]\n```'
    )

    result = ai_service.generate_flashcards("Some notes.")

    assert result == [{"question": "Q1", "answer": "A1"}]


@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_malformed_json_raises(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response("not valid json at all")

    with pytest.raises(ValueError):
        ai_service.generate_flashcards("Some notes.")


@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_empty_list_raises(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response("[]")

    with pytest.raises(ValueError):
        ai_service.generate_flashcards("Some notes.")


@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_missing_fields_raises(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response(
        '[{"question": "Only a question, no answer"}]'
    )

    with pytest.raises(ValueError):
        ai_service.generate_flashcards("Some notes.")


@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_api_failure_raises_runtime_error(mock_client_cls):
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("network error")
    mock_client_cls.return_value = mock_client

    with pytest.raises(RuntimeError):
        ai_service.generate_flashcards("Some notes.")


def test_generate_flashcards_empty_text_raises_value_error():
    with pytest.raises(ValueError):
        ai_service.generate_flashcards("")


def test_generate_flashcards_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        ai_service.generate_flashcards("Some notes.")


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_retries_on_503_then_succeeds(mock_client_cls, mock_sleep):
    good = MagicMock()
    good.text = '[{"question": "Q", "answer": "A"}]'
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        Exception("503 UNAVAILABLE: high demand"),
        good,
    ]
    mock_client_cls.return_value = mock_client

    result = ai_service.generate_flashcards("Some notes.")

    assert result == [{"question": "Q", "answer": "A"}]
    assert mock_client.models.generate_content.call_count == 2
    mock_sleep.assert_called_once()


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_gives_up_after_max_attempts(mock_client_cls, mock_sleep):
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("503 UNAVAILABLE")
    mock_client_cls.return_value = mock_client

    with pytest.raises(RuntimeError):
        ai_service.generate_flashcards("Some notes.")

    assert mock_client.models.generate_content.call_count == ai_service._DEFAULT_MAX_ATTEMPTS


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_does_not_retry_other_errors(mock_client_cls, mock_sleep):
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("404 NOT_FOUND")
    mock_client_cls.return_value = mock_client

    with pytest.raises(RuntimeError):
        ai_service.generate_flashcards("Some notes.")

    assert mock_client.models.generate_content.call_count == 1
    mock_sleep.assert_not_called()


@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_empty_response_raises_value_error(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response(None)

    with pytest.raises(ValueError):
        ai_service.generate_flashcards("Some notes.")


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_retries_on_timeout(mock_client_cls, mock_sleep):
    good = MagicMock()
    good.text = '[{"question": "Q", "answer": "A"}]'
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [Exception("Request timed out"), good]
    mock_client_cls.return_value = mock_client

    assert ai_service.generate_flashcards("Some notes.") == [{"question": "Q", "answer": "A"}]


@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_uses_gemini_model_env_var(mock_client_cls, monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "my-test-model")
    mock_client = _mock_client_with_response('[{"question": "Q", "answer": "A"}]')
    mock_client_cls.return_value = mock_client

    ai_service.generate_flashcards("Some notes.")

    assert mock_client.models.generate_content.call_args.kwargs["model"] == "my-test-model"


@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_default_model_when_env_unset(mock_client_cls, monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    mock_client = _mock_client_with_response('[{"question": "Q", "answer": "A"}]')
    mock_client_cls.return_value = mock_client

    ai_service.generate_flashcards("Some notes.")

    assert mock_client.models.generate_content.call_args.kwargs["model"] == ai_service._DEFAULT_MODEL


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.genai.Client")
def test_retries_one_request_at_a_time_until_success(mock_client_cls, mock_sleep):
    """Two 503 answers, then success: calls and pauses must strictly alternate,
    so a new request never starts before the previous one has answered."""
    events = []
    good = MagicMock()
    good.text = '[{"question": "Q", "answer": "A"}]'
    answers = [Exception("503 UNAVAILABLE")] * 2 + [good]

    def fake_generate_content(**kwargs):
        events.append("call")
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = fake_generate_content
    mock_sleep.side_effect = lambda seconds: events.append("pause")
    mock_client_cls.return_value = mock_client

    result = ai_service.generate_flashcards("Some notes.")

    assert result == [{"question": "Q", "answer": "A"}]
    assert events == ["call", "pause"] * 2 + ["call"]


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.genai.Client")
def test_gives_up_after_three_attempts_with_clear_message(mock_client_cls, mock_sleep):
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("503 UNAVAILABLE")
    mock_client_cls.return_value = mock_client

    with pytest.raises(RuntimeError, match="after 3 attempts"):
        ai_service.generate_flashcards("Some notes.")

    assert mock_client.models.generate_content.call_count == 3
    assert mock_sleep.call_count == 2


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.genai.Client")
def test_max_attempts_can_be_set_with_env_var(mock_client_cls, mock_sleep, monkeypatch):
    monkeypatch.setenv("GEMINI_MAX_ATTEMPTS", "5")
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("503 UNAVAILABLE")
    mock_client_cls.return_value = mock_client

    with pytest.raises(RuntimeError):
        ai_service.generate_flashcards("Some notes.")

    assert mock_client.models.generate_content.call_count == 5


@pytest.mark.parametrize("value", ["abc", "0", "-2", ""])
def test_invalid_max_attempts_env_var_falls_back_to_default(value, monkeypatch):
    monkeypatch.setenv("GEMINI_MAX_ATTEMPTS", value)

    assert ai_service._get_max_attempts() == ai_service._DEFAULT_MAX_ATTEMPTS


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.genai.Client")
def test_does_not_retry_quota_errors(mock_client_cls, mock_sleep):
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception(
        "429 RESOURCE_EXHAUSTED. You exceeded your current quota"
    )
    mock_client_cls.return_value = mock_client

    with pytest.raises(RuntimeError, match="daily quota"):
        ai_service.generate_flashcards("Some notes.")

    assert mock_client.models.generate_content.call_count == 1
    mock_sleep.assert_not_called()


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.time.monotonic")
@patch("backend.services.ai_service.genai.Client")
def test_stops_retrying_when_time_budget_is_used_up(mock_client_cls, mock_monotonic, mock_sleep):
    # start=0, then every later reading is past the total time budget
    mock_monotonic.side_effect = [0, 500, 500, 500, 500]
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("503 UNAVAILABLE")
    mock_client_cls.return_value = mock_client

    with pytest.raises(RuntimeError, match="after 1 attempt:"):
        ai_service.generate_flashcards("Some notes.")

    assert mock_client.models.generate_content.call_count == 1
    mock_sleep.assert_not_called()


def test_generate_flashcards_text_too_long_raises_value_error():
    with pytest.raises(ValueError, match="too long"):
        ai_service.generate_flashcards("x" * (ai_service._MAX_TEXT_CHARS + 1))


# ---------------------------------------------------------------------------
# generate_quiz
# ---------------------------------------------------------------------------

import json

_MC = {
    "question_type": "multiple_choice",
    "question": "Which organelle makes ATP?",
    "options": ["Nucleus", "Mitochondria", "Ribosome", "Golgi"],
    "answer": "Mitochondria",
}
_TF = {"question_type": "true_false", "question": "The sun is a star.", "answer": "true"}
_FIB = {"question_type": "fill_in_blank", "question": "Water boils at ____ degrees Celsius.", "answer": "100"}


@patch("backend.services.ai_service.genai.Client")
def test_generate_quiz_returns_typed_questions(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response(json.dumps([_MC, _TF, _FIB]))

    quiz = ai_service.generate_quiz("Some notes.")

    assert [q["question_type"] for q in quiz] == ["multiple_choice", "true_false", "fill_in_blank"]
    assert quiz[0]["options"] == ["Nucleus", "Mitochondria", "Ribosome", "Golgi"]
    assert quiz[1]["answer"] == "True"  # normalized by the card model rules
    assert "options" not in quiz[1]


@patch("backend.services.ai_service.genai.Client")
def test_generate_quiz_drops_malformed_questions(mock_client_cls):
    bad_items = [
        "not a dict",
        {"question_type": "essay", "question": "Q?", "answer": "A"},
        {**_MC, "answer": "Not an option"},
        {**_MC, "options": ["only", "two"]},
        {**_TF, "answer": "maybe"},
        {**_FIB, "question": "No blank in this sentence."},
        {"question_type": "true_false", "question": "", "answer": "True"},
    ]
    mock_client_cls.return_value = _mock_client_with_response(
        json.dumps(bad_items + [_MC, _TF, _FIB])
    )

    quiz = ai_service.generate_quiz("Some notes.")

    assert len(quiz) == 3


@patch("backend.services.ai_service.genai.Client")
def test_generate_quiz_too_few_valid_questions_raises(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response(json.dumps([_MC, _TF]))

    with pytest.raises(ValueError, match="enough valid quiz questions"):
        ai_service.generate_quiz("Some notes.")


@patch("backend.services.ai_service.genai.Client")
def test_generate_quiz_non_list_raises(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response('{"question": "Q"}')

    with pytest.raises(ValueError, match="not a list"):
        ai_service.generate_quiz("Some notes.")


@patch("backend.services.ai_service.genai.Client")
def test_generate_quiz_invalid_json_raises(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response("this is not json")

    with pytest.raises(ValueError, match="valid JSON"):
        ai_service.generate_quiz("Some notes.")


@pytest.mark.parametrize("text", ["", "   ", None, "x" * 10_001])
def test_generate_quiz_rejects_bad_text(text):
    with pytest.raises(ValueError):
        ai_service.generate_quiz(text)


# ---------------------------------------------------------------------------
# grade_short_answer
# ---------------------------------------------------------------------------


@patch("backend.services.ai_service.genai.Client")
def test_grade_short_answer_correct(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response(
        '{"correct": true, "feedback": "Matches the reference."}'
    )

    result = ai_service.grade_short_answer("What is ATP?", "Cell energy", "energy for cells")

    assert result == {"correct": True, "feedback": "Matches the reference."}


@patch("backend.services.ai_service.genai.Client")
def test_grade_short_answer_prompt_contains_all_three_texts(mock_client_cls):
    mock_client = _mock_client_with_response('{"correct": false, "feedback": "No."}')
    mock_client_cls.return_value = mock_client

    ai_service.grade_short_answer("QQQ?", "REFERENCE-ANSWER", "STUDENT-ANSWER")

    prompt = mock_client.models.generate_content.call_args.kwargs["contents"]
    assert "QQQ?" in prompt and "REFERENCE-ANSWER" in prompt and "STUDENT-ANSWER" in prompt


@patch("backend.services.ai_service.genai.Client")
def test_grade_short_answer_missing_feedback_gets_default(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response('{"correct": false}')

    assert ai_service.grade_short_answer("Q?", "A", "b")["feedback"] == "Not quite right."


@patch("backend.services.ai_service.genai.Client")
def test_grade_short_answer_missing_feedback_default_when_correct(mock_client_cls):
    mock_client_cls.return_value = _mock_client_with_response('{"correct": true, "feedback": ""}')

    assert ai_service.grade_short_answer("Q?", "A", "a")["feedback"] == "Correct."


@patch("backend.services.ai_service.genai.Client")
def test_grade_short_answer_feedback_is_capped(mock_client_cls):
    long_feedback = "x" * 1000
    mock_client_cls.return_value = _mock_client_with_response(
        json.dumps({"correct": True, "feedback": long_feedback})
    )

    assert len(ai_service.grade_short_answer("Q?", "A", "a")["feedback"]) == 300


@pytest.mark.parametrize(
    "reply",
    ['["correct"]', '{"correct": "yes", "feedback": "x"}', '{"feedback": "no verdict"}'],
)
@patch("backend.services.ai_service.genai.Client")
def test_grade_short_answer_bad_shape_raises(mock_client_cls, reply):
    mock_client_cls.return_value = _mock_client_with_response(reply)

    with pytest.raises(ValueError, match="expected shape"):
        ai_service.grade_short_answer("Q?", "A", "a")


@pytest.mark.parametrize(
    "args",
    [("", "A", "a"), ("Q?", "  ", "a"), ("Q?", "A", ""), (None, "A", "a"), ("Q?", "A", None)],
)
def test_grade_short_answer_rejects_empty_inputs(args):
    with pytest.raises(ValueError, match="non-empty"):
        ai_service.grade_short_answer(*args)


def test_grade_short_answer_rejects_too_long_answer():
    with pytest.raises(ValueError, match="too long"):
        ai_service.grade_short_answer("Q?", "A", "x" * (ai_service._MAX_ANSWER_CHARS + 1))


@patch("backend.services.ai_service.time.sleep")
@patch("backend.services.ai_service.genai.Client")
def test_grade_short_answer_api_failure_raises_runtime_error(mock_client_cls, mock_sleep):
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("404 NOT_FOUND")
    mock_client_cls.return_value = mock_client

    with pytest.raises(RuntimeError, match="Gemini API call failed"):
        ai_service.grade_short_answer("Q?", "A", "a")


@pytest.mark.parametrize(
    "reply, message",
    [
        ('["just a string"]', "not an object"),
        ('[{"answer": "A"}]', "valid 'question'"),
        ('[{"question": "Q"}]', "valid 'answer'"),
    ],
)
@patch("backend.services.ai_service.genai.Client")
def test_generate_flashcards_rejects_malformed_items(mock_client_cls, reply, message):
    mock_client_cls.return_value = _mock_client_with_response(reply)

    with pytest.raises(ValueError, match=message):
        ai_service.generate_flashcards("Some notes.")
