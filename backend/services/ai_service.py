"""AI service: the only file in this project allowed to call the Gemini API."""

import json
import logging
import os
import time

from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

_DEFAULT_MODEL = "gemini-3.8-flash"
_MAX_ATTEMPTS = 4
_BASE_WAIT_SECONDS = 3  # waits 3s, 6s, 12s between attempts
_REQUEST_TIMEOUT_MS = 20_000  # one stuck request must not hang the app
_RETRYABLE_MARKERS = ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "timed out", "timeout", "DEADLINE_EXCEEDED")

_PROMPT_TEMPLATE = """You are helping a student study. Read the text below and
generate 5 to 10 flashcards from it. Each flashcard must have a short
"question" and a concise "answer".

Return ONLY valid JSON, with no markdown formatting and no extra text,
in exactly this shape:

[
  {{"question": "...", "answer": "..."}},
  {{"question": "...", "answer": "..."}}
]

Text to generate flashcards from:
---
{text}
---
"""


def _get_model_name() -> str:
    """Model to use: GEMINI_MODEL env var if set, otherwise the default."""
    return os.environ.get("GEMINI_MODEL") or _DEFAULT_MODEL


def _get_client() -> "genai.Client":
    """Create and return the Gemini API client.

    Raises:
        RuntimeError: If GEMINI_API_KEY is not set in the environment.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Add it to your .env file."
        )
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=_REQUEST_TIMEOUT_MS),
    )


def _call_gemini_with_retry(client: "genai.Client", prompt: str) -> str:
    """Call Gemini, retrying temporary errors (overload, rate limit, timeout).

    Waits 3s, 6s, 12s between attempts. Any other error, or the last failed
    attempt, raises RuntimeError.
    """
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            response = client.models.generate_content(
                model=_get_model_name(),
                contents=prompt,
            )
            return response.text
        except Exception as exc:  # the Gemini SDK can raise several exception types
            message = str(exc)
            temporary = any(marker in message for marker in _RETRYABLE_MARKERS)
            logger.warning("Gemini attempt %d/%d failed: %s", attempt, _MAX_ATTEMPTS, exc)
            if temporary and attempt < _MAX_ATTEMPTS:
                time.sleep(_BASE_WAIT_SECONDS * 2 ** (attempt - 1))
                continue
            raise RuntimeError(f"Gemini API call failed: {exc}") from exc
    raise RuntimeError("Gemini API call failed: no attempts were made.")  # pragma: no cover


def generate_flashcards(text: str) -> list[dict]:
    """Call the Gemini API and return a list of {question, answer} dicts.

    Args:
        text: Raw study text pasted by the user.

    Returns:
        A list of dicts, each with "question" and "answer" keys.

    Raises:
        ValueError: If text is empty, or the API response is not valid
            JSON in the expected shape.
        RuntimeError: If the Gemini API call itself fails.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string.")

    client = _get_client()
    prompt = _PROMPT_TEMPLATE.format(text=text.strip())

    raw_output = _call_gemini_with_retry(client, prompt)

    if not isinstance(raw_output, str) or not raw_output.strip():
        raise ValueError("Gemini returned an empty response. Please try again.")

    cleaned = raw_output.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Gemini did not return valid JSON: {exc}. Raw output: {raw_output[:200]}"
        ) from exc

    if not isinstance(parsed, list) or not parsed:
        raise ValueError("Gemini response JSON was not a non-empty list.")

    cards: list[dict] = []
    for index, item in enumerate(parsed):
        if not isinstance(item, dict):
            raise ValueError(f"Item {index} in Gemini response is not an object.")
        question = item.get("question")
        answer = item.get("answer")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Item {index} is missing a valid 'question'.")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError(f"Item {index} is missing a valid 'answer'.")
        cards.append({"question": question.strip(), "answer": answer.strip()})

    return cards
