# Final Reflection: Yasir Nawaz

CSCI 4397/6397 Software Engineering and AI, Fall 2026. Project: SmartRecall.


## What I built and what I was responsible for

I led our three-person team and owned the backend AI integration: the Gemini service (`ai_service.py`, including flashcard generation, typed quiz generation and AI grading of short answers), the routes and pages for the deck library, quiz mode and short-answer practice, the quiz scoring service, app startup and database setup, and later the deployment work: retry and error handling, the Dockerfile, the GitHub Actions pipeline, the Render deployment, and the README, architecture and AI documents. Moustapha built the frontend (pages, styling, flip study mode) and the route tests. Alex built the database models, schema migrations, and the spaced-repetition, study-log and CSV code.

## What worked

- **A shared spec.** Because each of us used a separate AI chat, we pasted the same project brief (folder layout, exact function names, schema, rules) into every session. Code written in three different chats fit together on the first merge, and the layering rule (routes call services, services call models) stayed intact.
- **Pull requests with review and CI.** Having a teammate approve every change, and a pipeline that runs the tests on every push, caught real problems early, such as conflict markers that broke the test run and a startup bug that ignored the test database path.
- **Mocked tests.** Because Gemini is mocked, we could run hundreds of tests for free and offline, and the suite runs in about two seconds.

## What went wrong, and what I learned

Most of my learning came from the deployment, where the AI-written code met the real world:

- The first retry logic passed its tests but did not survive a real Gemini overload. Mocks only prove the code does what we wrote, not what the service really does.
- That same logic retried quota errors (`429`), which burned the free daily limit of 20 requests and left the live app unusable. I had to read the actual error message to understand the limit, then change the design: retry only temporary errors, one request at a time, and give a clear message for a quota error.
- A request with no timeout could hang, and an unexpected error showed a raw "Internal Server Error" page. I added a timeout and a safety net that shows a message on the form.
- Gemini's free tier hit us twice in different ways. A busy model answered `503 UNAVAILABLE` over and over, and a different day's testing used up the 20-requests-a-day quota (`429`) on the model we had chosen. Retrying cannot fix either one for long. The fix was operational, not code: list the models our key can use, switch to a small one (`gemini-3.5-flash-lite`) through the `GEMINI_MODEL` setting, and make it the default. I also learned that quota is counted per model and per project, so every teammate testing with the same key spends the same 20 requests.
- Deployment did not work the way I assumed. I thought the Render "Manual Deploy" menu was a choice between manual and automatic deploys, and that merging to `main` would update the live site. In fact Auto-Deploy is a separate setting under **Settings > Build & Deploy**, a merged fix was not live until a deploy ran, and an environment variable only takes effect after a restart. This cost us time during the last week, and my own notes had stated the wrong behaviour. I corrected the docs after reading the dashboard instead of the notes.
- Documents drafted by the AI described things we had not built (a rotating log file, a persistent disk, server-side input cleaning). I learned to check every claim in a document against the code, and I either fixed the code or corrected the document.

## How I used AI, and what I think of it

AI was most useful for getting a complete first draft quickly, for turning error messages into hypotheses, and for writing documentation and tests. It was least reliable where the real world mattered: library and model names that had been retired, assumptions about hosting limits, and error handling for failures it had never seen. The pattern that worked was: let the AI draft, run it for real, read the real error, and give the AI the evidence. Plausible-looking code is not evidence; a failing log line is. The detailed list of corrections is the audit log in `AI_USAGE.md`.

## What I would do differently

- Test against the real Gemini API (carefully, because of the free quota) from the first week instead of mostly in mocks.
- Deploy a first version early, instead of at the deadline, so hosting limits show up while there is time to react.
- Agree on which features get wired end to end before building the supporting code. Several pieces (spaced repetition, CSV, study log) are written and tested but have no page in the app yet, and I would rather have fewer features that are fully connected.

## What is left

The app generates flashcards or typed quiz questions (multiple choice, true/false, fill in the blank), lists saved decks, supports flip-card study mode, scores quizzes with the results saved to the study log, grades typed short answers with Gemini, and is deployed with CI. The progress dashboard, the rating buttons that drive spaced repetition and the CSV buttons are written and tested in the backend by teammates but may not have pages yet; see the status table in `README.md`.
