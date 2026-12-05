# SmartRecall

SmartRecall is an AI-powered flashcard study tool. Paste in your notes, and it uses the Google Gemini API to generate a set of question and answer flashcards, saves them to a database, and lets you read them or study them one card at a time in flip-card mode.

Built for CSCI 4397/6397 (Software Engineering and AI) at the University of Central Arkansas, Fall 2026.

**Team:** Yasir Nawaz, Moustapha Fofana, Alex Du

See [AI_USAGE.md](AI_USAGE.md) for how our team used AI tools to build this project, and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design.

## Live Demo

**https://smartrecall.onrender.com** (Render free tier)

- The free instance sleeps when idle, so the first request after a pause can take about a minute.
- Decks are stored in SQLite on the host's local disk, which is not guaranteed to survive a restart or redeploy.
- Flashcards come from Gemini's free tier, which allows about 20 requests per day per model and sometimes answers `503` when busy. If the live app shows a Gemini error, see [Troubleshooting](#troubleshooting). Running the app locally with your own key (see [Getting Started](#getting-started)) always works.

## Features

Status of each feature. "Backend" means the code and tests exist but no page or button in the app uses it yet.

| Feature | Status | Where |
|---|---|---|
| Generate flashcards from pasted notes (Gemini) | Done, in the app | `services/ai_service.py`, `routes/flashcards.py` |
| Decks and cards saved in SQLite, deck page, `/deck/<id>` | Done, in the app | `models/deck.py`, `models/card.py` |
| Flip-card study mode (`/deck/<id>/study`) | Done, in the app | `templates/study_flip.html`, `static/js/app.js` |
| Shared layout, styling, loading state on Generate | Done, in the app | `templates/base.html`, `static/css/style.css` |
| Automatic Gemini retry, timeout and clear quota message | Done, in the app | `services/ai_service.py` |
| Automatic database setup and schema migration | Done, in the app | `app.py`, `models/migrations.py` |
| Deck library on the home page (every saved deck, card counts, links) | Done, in the app | `routes/flashcards.py`, `templates/_deck_list.html` |
| Quiz generation: multiple choice, true/false, fill-in-the-blank (choose "Quiz questions" on the home page) | Done, in the app | `services/ai_service.py` (`generate_quiz`), `routes/flashcards.py` |
| Quiz mode with scoring and review (`/deck/<id>/quiz`), answers saved to the study log | Done, in the app | `services/quiz_service.py`, `routes/decks.py`, `templates/study_quiz.html` |
| AI-graded short answers (`/deck/<id>/short-answer`, Gemini checks the typed answer) | Done, in the app | `ai_service.grade_short_answer`, `quiz_service.grade_card_answer`, `templates/short_answer.html` |
| Spaced repetition: rate each card Easy, Medium or Hard in flip mode; due cards come first | Done, in the app | `services/spaced_repetition.py`, `routes/study.py`, `templates/study_flip.html` |
| Progress dashboard (`/dashboard`): cards studied, quiz accuracy, daily streak | Done, in the app | `services/progress_service.py`, `models/study_log.py`, `routes/dashboard.py`, `templates/dashboard.html` |
| Deck CSV export (button on the deck page) and import (form on the home page) | Done, in the app | `services/csv_service.py`, `routes/transfer.py` |
| Question types in the data model (flashcard, multiple choice, true/false, fill-in-the-blank) | Backend | `models/card.py` |
| Docker image, CI pipeline, deployment | Done | `Dockerfile`, `.github/workflows/ci.yml` |

Every feature in the original proposal is now wired into the app. The dashboard, rating buttons and CSV controls use simple working templates that can be restyled without changing any Python.

## Tech Stack

- Backend: Python, Flask, served by gunicorn in production
- Database: SQLite
- AI: Google Gemini API (`google-genai` SDK, default model `gemini-3.5-flash-lite`)
- Frontend: Jinja2 templates, HTML, CSS, vanilla JavaScript
- Testing: pytest, pytest-cov, pytest-mock
- CI/CD and deployment: GitHub Actions, Docker, Render

## Getting Started

These steps assume you only have the GitHub link and a fresh computer.

### 1. Install the prerequisites

- **Python 3.10 or newer.** Download from https://www.python.org/downloads/. On Windows, check the box **"Add python.exe to PATH"** on the first installer screen. Confirm it worked:
  ```
  python --version
  ```
- **Git** (https://git-scm.com/downloads) or **GitHub Desktop** (https://desktop.github.com/).
- A **free Google Gemini API key** (see step 4).

If the repository is private, ask a team member to invite your GitHub account as a collaborator before you try to clone it.

### 2. Clone the repository

```
git clone https://github.com/YasirNawaz-Codez/smartrecall.git
cd smartrecall
```

(With GitHub Desktop: File, Clone repository, paste the URL, then open the folder in a terminal.)

All commands below are run from this project root folder, the one that contains `backend/`, `frontend/`, and `database/`.

### 3. Create a virtual environment and install dependencies

A virtual environment keeps this project's packages separate from the rest of your computer.

**Windows (Command Prompt or PowerShell):**
```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r backend/requirements.txt
```

**macOS / Linux:**
```
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r backend/requirements.txt
```

When the environment is active you will see `(.venv)` at the start of your terminal line.

### 4. Get a Gemini API key and add it to `.env`

1. Go to https://aistudio.google.com/apikey and sign in with any Google account.
2. Click **Create API key** and copy it. The free tier is enough for this project and needs no credit card.
3. In the project root, copy the example file to a new file named `.env`:

   **Windows:**
   ```
   copy .env.example .env
   ```
   **macOS / Linux:**
   ```
   cp .env.example .env
   ```
4. Open `.env` in any text editor and replace the placeholder with your real key:
   ```
   GEMINI_API_KEY=your_real_key_here
   FLASK_SECRET_KEY=any_random_string
   ```
   Do not add quotes or spaces around the values. The `.env` file is listed in `.gitignore`, so it will never be committed. **Never commit or share your API key.**

### Optional settings

All settings are environment variables (put them in `.env` locally, or in the host's dashboard when deployed).

| Variable | Required | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | Yes | Your Google Gemini API key. |
| `FLASK_SECRET_KEY` | Recommended | Any long random string. |
| `GEMINI_MODEL` | No | Gemini model to use. Defaults to `gemini-3.5-flash-lite`. Set this if Google retires the default, the model is overloaded, or its free daily quota runs out. Each model has its own daily quota. |
| `GEMINI_MAX_ATTEMPTS` | No | How many times to try one request when Gemini is busy. Default 3. |
| `DATABASE_PATH` | No | Where the SQLite file lives. Defaults to `database/smartrecall.db`. |
| `PORT` | No | Port for the Docker image. Hosts such as Render set this for you. |

### 5. Run the app

```
python -m backend.app
```

Then open **http://127.0.0.1:5000** in your browser.

There is no database setup step. On first launch the app creates `database/smartrecall.db` and its tables automatically from `database/schema.sql`.

### 6. Try it

1. Paste a few paragraphs of notes into the text box.
2. Click **Generate**.
3. Wait a few seconds. You should land on a deck page listing the generated flashcards. If Gemini is busy the app retries by itself, so this can take up to about a minute.
4. Click **Study this deck** to flip through the cards one at a time (click a card or press Space to flip, arrow keys to move).

To stop the server, press `Ctrl+C` in the terminal.

## Running the Tests

With the virtual environment active, from the project root:

```
python -m pytest --cov=backend --cov-report=term-missing
```

The tests do **not** need an API key or an internet connection. The Gemini API is mocked in every test, and each test uses a temporary database, so your real data is never touched.

The coverage table in the output shows, per file, which lines ran during the tests and which line numbers did not. The same command runs automatically on GitHub for every push and pull request, and fails if total coverage drops below 80 percent.

## CI/CD and Deployment

```
developer branch --> pull request --> GitHub Actions (tests) --> teammate approval --> merge to main --> Render builds the Docker image and deploys
```

### Continuous integration (GitHub Actions)

The workflow is `.github/workflows/ci.yml`. On every push to `main` and every pull request targeting `main` it:

1. checks out the code and sets up Python 3.12,
2. installs `backend/requirements.txt`,
3. runs `python -m pytest --cov=backend --cov-report=term-missing --cov-fail-under=80`.

No secrets are needed because Gemini is mocked in every test. Results are on the repository's **Actions** tab and as the check at the bottom of each pull request. Our team rule (see [CLAUDE.md](CLAUDE.md)) is that no pull request merges to `main` without a review by a teammate who did not write it.

### Docker

The `Dockerfile` builds a `python:3.12-slim` image, installs the requirements, copies the project in, and starts gunicorn:

```
gunicorn "backend.app:create_app()" --bind 0.0.0.0:${PORT} --workers 1 --timeout 180
```

The quotes and parentheses matter: `create_app()` is an application factory, so gunicorn must call it. `.dockerignore` keeps `.env`, `.git`, and local databases out of the image.

Run it locally (needs Docker Desktop):

```
docker build -t smartrecall .
docker run -p 8000:8000 --env-file .env smartrecall
```

Then open http://localhost:8000.

### Deployment (Render)

The live app runs on Render as a Docker web service connected to this repository's `main` branch.

To deploy your own copy:

1. On https://render.com choose **New + > Web Service** and connect this GitHub repository.
2. Branch `main`, runtime **Docker**, instance type **Free**.
3. Under **Environment** add `GEMINI_API_KEY` and `FLASK_SECRET_KEY` (and optionally the variables in the table above). Never commit these.
4. Create the service. The first build takes a few minutes. Render then shows the public URL.

Continuous deployment is Render's **Auto-Deploy** setting (service **Settings > Build & Deploy**). With **On Commit** every merge to `main` deploys automatically. With it off, deploy by hand from the service page with **Manual Deploy > Deploy latest commit**.

Limits of the free setup: the instance sleeps when idle, its disk is not persistent, and Gemini's free tier has daily limits. These are described under [Live Demo](#live-demo).

## Project Structure

```
smartrecall/
├── backend/
│   ├── app.py                  Flask app factory, database setup and migration on startup
│   ├── routes/                 HTTP routes (flashcards.py: /, /generate, /deck/<id>, /deck/<id>/study)
│   ├── services/               Business logic
│   │   ├── ai_service.py         the only file that calls Gemini (retry, timeout, validation)
│   │   ├── spaced_repetition.py  review scheduling (easy / medium / hard)
│   │   └── csv_service.py        deck CSV export and import
│   ├── models/                 Database access
│   │   ├── deck.py, card.py      decks and cards
│   │   ├── study_log.py          study history for the dashboard
│   │   └── migrations.py         upgrades older databases to the latest schema
│   └── requirements.txt
├── frontend/
│   ├── templates/              Jinja2 pages (base, index, deck, study_flip, study_quiz, short_answer, _deck_list; dashboard is an empty placeholder)
│   └── static/                 CSS, JavaScript, font, logo
├── database/
│   └── schema.sql              Latest table definitions (smartrecall.db is created at runtime)
├── testing/                    pytest test suites
├── docs/                       Architecture, project context, workflow and feature documents
├── .github/workflows/ci.yml    CI pipeline
├── Dockerfile, .dockerignore   Container image
├── AI_USAGE.md                 How we used AI tools, with the AI audit log
├── CLAUDE.md                   Project rules for AI coding assistants
└── .env.example                Template for your local .env file
```

The code follows a strict layering rule: routes call services, services call models, and models talk to the database. Routes never call the database or the Gemini API directly. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full design.

## Troubleshooting

| Problem | Fix |
|---|---|
| `pip` or `pytest` is "not recognized" | Always run them through Python: `python -m pip ...` and `python -m pytest ...`. If `python` itself is not recognized, reinstall Python and check "Add python.exe to PATH". |
| `ModuleNotFoundError` when starting | Run the app from the project root with `python -m backend.app`, not from inside `backend/`. Also make sure the virtual environment is active. |
| Error box says `GEMINI_API_KEY is not set` | The `.env` file is missing, misnamed (it must be exactly `.env`), or not in the project root. |
| Error box shows `503 UNAVAILABLE` | Google's servers are busy. The app already retries up to 3 times, one request after the other, so wait a minute and click Generate again. |
| Error box says the free daily quota is used up (`429`) | The free tier allows about 20 requests per day per model and the app does not retry this error. Wait for the quota to reset, set `GEMINI_MODEL` to another model your key can use, or use a key from a different Google AI Studio project. |
| Error box says the model is overloaded (`503 UNAVAILABLE`) again and again | The default model is busy on Google's side. Pick another small model your key can use (list them with the command in `.env.example`) and set `GEMINI_MODEL`, locally in `.env` and on Render under **Environment**. |
| Error box shows `404 NOT_FOUND` for the model | Google retired the model name. Set the `GEMINI_MODEL` environment variable to the replacement named in the error message. |
| Error box shows `API key not valid` | Re-copy the key from https://aistudio.google.com/apikey and check for stray spaces in `.env`. |
| Live app takes a minute to load | The Render free instance was asleep. Wait and refresh. |
| Port 5000 already in use | Stop the other program using it, or change the port in the last line of `backend/app.py`. |

## License and Course Use

This is a student project for academic use.
