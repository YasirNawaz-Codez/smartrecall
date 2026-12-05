# AI Usage in SmartRecall

CSCI 4397 / CSCI 6397: Software Engineering and AI, Fall 2026, University of Central Arkansas
Team: Yasir Nawaz, Moustapha Fofana, Alex Du

This document describes how our team used AI tools to build SmartRecall, how we kept those tools consistent across three people, and how we checked their output before trusting it.

## 1. AI tools used

| Tool | Where it was used | Who used it |
|---|---|---|
| Claude (chat) | Planning, drafting code, debugging, writing PR descriptions and documentation, and drafting the Dockerfile, CI workflow, retry logic and deployment steps | Yasir, Alex |
| Claude Code | Drafting and iterating on test code | Moustapha |
| Google Gemini API (`gemini-3.5-flash-lite`) | Inside the app itself: turns pasted notes into flashcards at runtime | The app (called only from `backend/services/ai_service.py`) |

There are two different kinds of AI use in this project, and it is worth keeping them apart:

1. **AI as a development tool.** Claude helped us write and debug the code.
2. **AI as an application component.** Gemini is part of the running product. Its output is treated as untrusted input and validated before it reaches the database or the UI.

## 2. Shared standards across separate AI sessions

Each teammate worked in a separate AI chat, so without a shared spec the three sets of generated code would not have fit together. We handled this two ways:

- **`CLAUDE.md`** in the repo root describes the stack, the layering rule (routes call services, services call models, models call the database), and the coding conventions.
- **A project context brief** (the full spec: folder structure, exact function signatures, database schema, coding conventions, and file ownership) was pasted at the start of every teammate's AI session before any task prompt. This is what made code from three independent sessions integrate. For example, Moustapha's form field name `text` and the `deck.name` / `cards` variables in his templates matched the route Yasir wrote, and Alex's `create_deck`, `get_deck`, `save_cards`, and `get_cards` signatures matched what the route calls.

## 3. Who used AI for what

| Person | Files | How AI was used |
|---|---|---|
| Yasir | `backend/services/ai_service.py`, `backend/routes/flashcards.py`, `backend/app.py`, `testing/test_ai_service.py`, `Dockerfile`, `.dockerignore`, `.github/workflows/ci.yml`, README and the architecture and AI documents | Claude drafted the code from the shared spec, then the retry and error handling, the Docker image, the CI workflow and the documentation. Yasir ran everything, deployed it on Render, debugged failures against real error output and logs, and corrected it (see section 5). |
| Alex | `database/schema.sql`, `backend/models/` (deck, card, study_log, migrations), `backend/services/spaced_repetition.py`, `backend/services/csv_service.py`, `backend/services/progress_service.py`, `backend/routes/study.py`, `backend/routes/transfer.py`, `backend/routes/dashboard.py`, `testing/test_models.py`, `testing/conftest.py` and the tests for each of those modules | Claude helped draft the models and the test suites. Alex listed every branch, wrote tests to reach each one, and checked results against the real code (PR #1, #5, #10). Alex's own account of AI use on these files belongs in his individual audit log. |
| Moustapha | `frontend/` (templates, CSS, JavaScript, flip study mode), `testing/test_routes.py`, `pytest.ini` | Claude Code helped write the templates and the route integration tests. Moustapha reviewed each test before committing (PR #3, #11). His own account of AI use on the later frontend work belongs in his individual audit log. |

## 4. How we verified AI output

We did not treat generated code as correct because it looked plausible. Our checks were:

- **Human review on every PR.** Every pull request was approved by a teammate other than its author before merging.
- **Running the code.** Each person ran their files locally against real inputs, not just the tests.
- **Mocked tests.** The Gemini API is mocked in every test, so tests are repeatable, cost nothing, and need no API key. Model and route tests use a temporary SQLite database, and a guard in the model tests fails if any test touches the real `database/smartrecall.db`.
- **Automated checks on every PR.** A GitHub Actions workflow runs the whole test suite on every push and pull request and fails if coverage drops below 80 percent. Combined backend coverage is currently about 99 percent. Coverage only shows which lines ran, so the tests also assert on returned values and error messages.
- **Real deployment checks.** AI-suggested deployment steps were tried on the real Render service and judged by its real logs, not by whether they looked right (rows 8 to 13 below).
- **Validating the Gemini output.** `ai_service.py` checks that the response is valid JSON in the expected shape, with non-empty `question` and `answer` strings, and raises a clear error otherwise. Malformed AI output never reaches the database.
- **Secrets.** The API key lives only in a local `.env` file, which is gitignored. `.env.example` shows the format.

## 5. AI audit log: where AI output was wrong or needed correction

These are real problems we hit and fixed. They are the main evidence that AI output was checked rather than copied.

| # | What the AI produced | What went wrong | How we caught it | Fix |
|---|---|---|---|---|
| 1 | `ai_service.py` first used the `google-generativeai` package | That package is deprecated | pytest printed a deprecation warning | Switched to the current `google-genai` SDK and updated the tests and `requirements.txt` |
| 2 | Model name `gemini-2.0-flash` | Google retired the model; the live API returned a 404 | The app showed the error message when we ran it for real | Updated to `gemini-3.8-flash`, which the error message named |
| 3 | The Generate button appeared to do nothing when something failed | The route caught the error and re-rendered the form, but the template had no place to show it | Debugging a "silent refresh" | Added a visible error box to `index.html` |
| 4 | Database startup | Nothing created the tables, so a fresh clone failed with `no such table: decks` | Moustapha's route tests exposed it | Added `init_db()` in `app.py` to create tables on startup |
| 5 | First draft of `init_db()` re-ran `CREATE TABLE` on every start | It would crash on the second launch, because `schema.sql` has no `IF NOT EXISTS` | Tested a simulated restart before shipping | Check whether the `decks` table exists first, and only then run the schema |
| 6 | `init_db()` used a hardcoded database path | Ignored `DATABASE_PATH`, and `app = create_app()` ran at import time, so the test suite quietly created a real `smartrecall.db` | Reviewer feedback from a teammate | Read `DATABASE_PATH` like the models do, and build the app only under `if __name__ == "__main__"` |
| 7 | A stash/merge during a branch switch | Left unresolved conflict markers in `app.py`, a syntax error that broke test collection on `main` | Alex noticed when `test_routes.py` failed to collect | Restored the correct file, verified it parses and the suite passes |

| 8 | Retry logic that tried a request 3 times, waiting 2 and 4 seconds, with no request timeout | Too little patience and no protection against a stuck request: during a long Gemini overload every attempt got `503` and the live site still showed the error | Render log showed `attempt 1/3, 2/3, 3/3` all failing | Redesigned: one request at a time (a new request only after the previous one has answered), a fixed 2 second pause, a 20 second timeout per request and a 100 second total limit. The number of attempts stays at 3, as in our feature plan, and can be changed with `GEMINI_MAX_ATTEMPTS` because every attempt can use free quota |
| 9 | The same retry also retried `429` quota errors | Retrying a quota error cannot succeed and spends more of the 20-requests-per-day free quota, which the live app then ran out of | The live site returned `429 RESOURCE_EXHAUSTED ... limit: 20` | `429` is no longer retried and shows a clear message that points to the `GEMINI_MODEL` setting |
| 10 | Gemini client created with no request timeout | A single request could hang with no answer | Flask log showed a Gemini call that started and never returned for about 90 seconds | Added a 20-second timeout per request |
| 11 | Live site showed a raw "Internal Server Error" page | The route only handled `ValueError` and `RuntimeError`. The exact cause was not captured in the logs we had; an empty Gemini answer was the most likely one | Screenshot of the live site | Empty answers now raise a normal error, unexpected errors show a message on the form instead of a raw 500 page, and a test covers each |
| 12 | Architecture document described a rotating `app.log`, a persistent disk and server-side prompt sanitizing | None of these existed: logs go to the console, the free host's disk is not persistent, and the length limit was only in the browser | Re-reading the documents against the code before submission | Added a server-side length limit with a test and corrected the documents |
| 13 | Notes written for the submission said Render deploys automatically from `main` | The Render dashboard showed the deploys as "Manual" | Screenshot of the Render deploys page | README now explains the Auto-Deploy setting and does not claim it is on |
| 14 | Quiz and short-answer features (deck library, `generate_quiz`, `grade_short_answer`, `quiz_service`, quiz and short-answer pages) drafted with Claude | Needed one Gemini helper shared by three prompts, malformed quiz questions from the model must not break a whole quiz, and the grading prompt must treat the student's text as data | Claude's code was run against 75 new mocked-Gemini tests (357 total, 99% coverage) before use; the quiz validity rules reuse the card model instead of duplicating them | Yasir |
| 15 | Default model `gemini-3.8-flash` kept as the default after the first live tests | Every test of the quiz features ended in `503 UNAVAILABLE` (overloaded) or `429` (the free 20-requests-a-day quota for that model was used up by earlier testing). Retry cannot fix a used-up quota, and the larger model was busy | Asked Google for the models the key can use, switched to the small `gemini-3.5-flash-lite` (set `GEMINI_MODEL`, then made it the default), and the app answered at once. Quota is counted per model, so a new model starts with a fresh quota | Yasir |
| 16 | Notes, and my own assumption, that merging to `main` deploys the live site automatically | The Render **Manual Deploy** menu looked like a deploy-mode setting, and a merged fix was not on the live site. Auto-Deploy is a separate setting (**Settings > Build & Deploy**), and an environment variable such as `GEMINI_MODEL` only takes effect after a restart | Checked the Render dashboard instead of trusting the text, corrected the docs to say a deploy may need to be started by hand, and set `GEMINI_MODEL` in Render's **Environment** page | Yasir |

Lessons we took from this: AI-generated code needs to be run, not just read; deprecated or retired APIs are a common AI failure; a high coverage number on one file can hide a low number for the whole feature (a single-file 95 percent coverage figure turned out to be 24 percent across the backend until route tests were added); and an AI's retry or error handling has to be tested against the real service's failure modes (overload, quota, hangs), because mocked tests only prove the code does what we wrote.

## 6. Rules the team follows

- No AI-generated code is merged without a review by a different teammate.
- AI output used at runtime (Gemini responses) is validated before use.
- Secrets are never committed.
- Tests never call the real Gemini API and never touch the real database.
- Anything an AI tool contributes to a PR is disclosed in that PR's description.

## 7. Known limitations

- The running app has three Gemini features: flashcard generation, quiz question generation (multiple choice, true/false, fill in the blank) and grading of typed short answers. Generated quiz questions are validated by the card model's rules and malformed ones are dropped; a short-answer verdict is Gemini's judgment and can be wrong, so the page always shows the reference answer. Quiz scoring itself uses no AI. Spaced repetition, CSV import and export, and the study log exist as tested backend code (the study log is written to by quizzes), but the rating buttons, CSV buttons and the dashboard page are not built.
- Gemini's free tier allows about 20 requests per day per model and sometimes returns `503 UNAVAILABLE` during high demand. The app retries `503` and timeouts automatically (up to 3 times by default, one request at a time) but cannot retry past the daily quota. The `GEMINI_MODEL` setting lets the deployment switch models without a code change.
- The free Render host sleeps when idle and its disk is not persistent, so saved decks may reset after a restart.
- Generated flashcards are not fact-checked by the app. A student should still verify them against their source notes.
