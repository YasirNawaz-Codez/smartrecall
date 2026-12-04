# SmartRecall — Architecture

CSCI 4397 / CSCI 6397: Software Engineering and AI
University of Central Arkansas, Fall 2026
Team: Yasir Nawaz, Moustapha Fofana, Alex Du

## 1. High-Level Diagram

```mermaid
flowchart LR
    subgraph Client["User's Browser"]
        UI[HTML Pages + JS]
    end

    subgraph Server["Single Flask Process (local machine / free host)"]
        direction TB
        Routes[Flask Routes / Controllers]
        Services[Service Layer]
        AIService[ai_service.py]
        Models[Models / DB Access Layer]
        Templates[Jinja2 Templates + Static Files]
    end

    DB[(SQLite File\nsmartrecall.db)]
    Gemini[[Google Gemini API]]

    UI <-- HTTP requests / rendered HTML --> Routes
    Routes --> Templates
    Routes --> Services
    Services --> AIService
    Services --> Models
    AIService <-- HTTPS/JSON --> Gemini
    Models <-- SQL --> DB
```

There is **one running process**: a single Flask application. It renders pages, exposes JSON endpoints for the interactive quiz features, and talks to SQLite and Gemini internally. There is no separate frontend server and no microservices.

## 2. Backend

**Structure: monolithic, not microservices.**
For a team of three working over roughly ten weeks, a single Flask application is far easier to develop, test, and deploy than splitting the app into separate services communicating over a network. A microservice split (e.g., a separate "AI service" and "flashcard service") would add deployment complexity, inter-service networking, and failure handling that is not justified by the app's scale. Internally, however, the monolith is organized into layers so it *behaves* like it's modular, even though it deploys as one unit:

- **Routes/Controllers** — receive HTTP requests, handle input validation, call services, return rendered templates. (`routes/flashcards.py`: `/`, `/generate`, `/deck/<id>`, `/deck/<id>/study`.)
- **Services** — business logic: the AI wrapper (`ai_service.py`), spaced-repetition scheduling (`spaced_repetition.py`) and CSV export/import (`csv_service.py`). Routes never call the AI API or the database directly; they always go through this layer.
- **Models** — thin data-access layer around SQLite: `deck.py`, `card.py`, `study_log.py`, plus `migrations.py`, which upgrades an older database to the latest schema.

**Implementation status.** The generate flow (flashcards or typed quiz questions), the deck library, deck pages, flip study mode, quiz mode with scoring, and AI-graded short answers are wired end to end; quiz and short-answer results are written to the study log. The spaced-repetition and CSV code is implemented and tested at the service/model level but is not yet connected to any route or page, and the dashboard page is not built.

**Hosting.** During development, the app runs locally (`python -m backend.app`). The deployed app runs on **Render's free tier** as a Docker web service connected to the `main` branch of the GitHub repository, served by gunicorn (`gunicorn "backend.app:create_app()"`). See section 6 for the pipeline.

**Containers.** A single `Dockerfile` builds the Flask app image (`python:3.12-slim`, requirements installed, gunicorn as the start command). It makes the "works on my machine" problem go away across three teammates and makes deployment a matter of pointing the host at the repository. `.dockerignore` keeps `.env`, `.git` and local databases out of the image.

**Security.** Given the size and audience of this project, security is deliberately lightweight but not absent:
- The Gemini API key and Flask `SECRET_KEY` are stored in environment variables (a `.env` file locally, excluded from Git via `.gitignore`; the host's environment settings when deployed), never hardcoded or committed.
- User-supplied text sent to Gemini is length-capped at 10,000 characters, both in the browser form and again on the server in `ai_service.py`. The prompt tells Gemini to return only JSON, and the reply is validated before use (section 4), which limits what pasted content can do. We do not claim this removes prompt injection entirely.
- The optional multi-user/login feature was not built, so the app has no accounts or passwords.
- No sensitive personal data is collected, so there is no additional compliance surface (no payment info, no health data, etc.).

## 3. Database

**Choice:** SQLite, file-based.

**Hosting:** The `.db` file lives on the same filesystem as the Flask app. Locally, that's each teammate's machine during development. On Render's free tier it lives on the container's local disk, which is **not persistent**: saved decks can disappear when the service restarts or redeploys, and the tables are simply recreated on the next start. A paid persistent disk or a hosted database would fix this and was out of scope. SQLite is a deliberate simplicity trade-off for a class project: it needs no separate database server, no connection pooling, and no network hop between the app and the data.

**Schema and migrations:** `database/schema.sql` always describes the latest schema, so a new database is created at the latest version directly. A database created by an older version of the app is upgraded at startup by `backend/models/migrations.py`, which uses SQLite's `PRAGMA user_version` as the version number (0 = original decks and cards, 1 = quiz question types, 2 = `study_log` table). Every step is safe to run twice. Tables: `decks`, `cards` (with `question_type`, `options`, `difficulty`, `next_review_date`) and `study_log` (one row per review or quiz answer).

**Mirroring/backup:** No live replication is planned; that's overkill for this project's scale and would require infrastructure we don't need. Instead:
- The schema (`schema.sql`) and the migration steps are committed to Git, so the database structure can be recreated from scratch at any time.
- `csv_service.py` can export a deck to CSV and import it back, which is the way to keep a copy of a deck (not yet exposed in the UI).
- Local teammates can reset a corrupted development database by deleting `database/smartrecall.db`; it is recreated on the next start. There are no automated backups.

**Logging:** Python's built-in `logging` module is configured in `app.py` to write to the console (standard output) at INFO level, which Render collects and shows on the service's **Logs** page. It records each failed Gemini attempt (attempt number and the error, never the pasted study text), a note when a retry succeeds, quota errors, and unexpected exceptions with their stack trace. This gives us a debugging trail without an external logging service; there is no log file or request-level audit log.

## 4. AI Integration (Google Gemini API)

**Where it's integrated:** At the **service layer**, in a dedicated `ai_service.py` module. Routes never call the Gemini API directly — they call `ai_service.generate_flashcards(text)`, `ai_service.generate_quiz(text)` or, through `quiz_service`, `ai_service.grade_short_answer(...)`. Quiz scoring itself is plain Python in `quiz_service.py` and makes no AI call. This keeps the AI calls isolated, swappable (we could switch to a different model provider later by only changing this one file), and easy to unit test with mocked responses.

**What level it operates at:**
- **Generation time only** — Gemini is called synchronously when a user submits text to generate a new study set. It is not called on every page load or on a background schedule.
- **Reliability.** Each request has a 20-second timeout. If Gemini answers `503` (overloaded) or times out, the service waits 2 seconds and tries again, strictly one request at a time (a new request starts only after the previous one has answered), up to 3 attempts (the `GEMINI_MAX_ATTEMPTS` setting changes this) or 100 seconds in total. A `429` (free daily quota used up) is not retried, because retrying only spends more quota; the user gets a clear message instead. The model name can be changed with the `GEMINI_MODEL` environment variable without a code change.
- The service layer sends a structured prompt (with an explicit instruction to return JSON) and parses the response into our internal data model (question, answer/options, type, difficulty tag) before it ever reaches the database or the UI.
- All AI output is treated as **untrusted input to be validated**, not as ground truth: the service layer checks that the response is well-formed JSON with the expected fields before saving it, and a human teammate spot-checks generated content per our team's working agreement in the proposal.

## 5. Frontend

**Decision:** Server-rendered HTML/CSS/JavaScript using Flask's built-in Jinja2 templating — no separate frontend framework (React/Vue) and no separate frontend server.

**How this fits with the Flask services:** There is no second server. The same Flask process that handles our backend routes also renders the HTML pages and serves static assets (CSS/JS). Concretely:
- Flask's `template_folder` and `static_folder` are pointed at a top-level `frontend/` directory, so the frontend code is organized and version-controlled separately from backend logic even though it executes inside the same process.
- Routes that render full pages (e.g., viewing a deck) return a rendered Jinja2 template.
- The interactive behavior that exists today (the character counter, the loading state on Generate, and flip-card study mode with keyboard shortcuts) is vanilla JavaScript in `frontend/static/js/app.js` working on the page the server already rendered; flipping and moving between cards needs no further requests. The one JSON endpoint is `POST /deck/<id>/grade`, used by the short-answer page to have Gemini grade a typed answer; quiz answers are an ordinary form post. A JSON endpoint for easy/medium/hard ratings is not built yet.

This means the "frontend" is a real, separately organized part of the codebase — it is just not a separately *running* process. We chose this over a React/Flask-API split specifically to reduce moving parts for a three-person team on a ten-week timeline: no build step, no CORS configuration, no separate deployment target for the UI.

## 6. CI/CD and Deployment Pipeline

```mermaid
flowchart LR
    Dev[Feature branch] --> PR[Pull request]
    PR --> CI[GitHub Actions: pytest + coverage gate]
    CI --> Review[Teammate review and approval]
    Review --> Main[Merge to main]
    Main --> Render[Render builds the Dockerfile and deploys]
    Render --> Live[Live app]
```

- **CI** (`.github/workflows/ci.yml`): on every push to `main` and every pull request to `main`, installs the requirements on Python 3.12 and runs `pytest --cov=backend` with `--cov-fail-under=80`. Gemini is mocked, so no secrets are needed in CI.
- **Review rule:** no pull request merges without approval from a teammate who did not write it (`CLAUDE.md`).
- **CD:** Render builds the `Dockerfile` from the `main` branch. Whether a merge deploys by itself depends on the service's **Auto-Deploy** setting; otherwise a deploy is started by hand from the Render dashboard.
- **Configuration:** `GEMINI_API_KEY` and `FLASK_SECRET_KEY` are Render environment variables. Optional: `GEMINI_MODEL`, `GEMINI_MAX_ATTEMPTS`, `DATABASE_PATH`.
- **Limits of the free setup:** the instance sleeps when idle (first request about a minute), the disk is not persistent, and Gemini's free tier allows about 20 requests per day per model.

## 7. Summary of Trade-offs

| Decision | Why | Trade-off accepted |
|---|---|---|
| Monolithic Flask app | Simplicity for small team/timeline | Less horizontal scalability (not needed here) |
| SQLite | Zero-config, file-based | No built-in replication/concurrency at scale |
| AI called at service layer only | Testability, isolation, provider-swappable | Slightly more boilerplate than calling Gemini directly in routes |
| Server-rendered frontend | No build tooling, no separate server/deploy target | Less componentized, harder to reuse UI pieces than React |
| Render free tier + Docker | Free, deploys straight from GitHub | Sleeps when idle, non-persistent disk, so decks can reset |
| Sequential Gemini retries with a time limit | Respects the free quota and never overlaps requests | A long overload can keep a user waiting up to about a minute |
