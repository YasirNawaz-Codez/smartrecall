# Final Reflection: Moustapha Fofana

CSCI 4397/6397 Software Engineering and AI, Fall 2026. Project: SmartRecall.


## What I built and what I was responsible for

I owned the frontend and the route tests. On the frontend I built the home page with the paste-your-notes form, the deck page, the shared layout (`base.html`), the styling (`style.css`), the logo, and flip-card study mode (`study_flip.html` with `app.js`), which lets a student go through a deck one card at a time and turn each card over to check the answer (PR #3, PR #11). On the testing side I wrote the route integration tests (`testing/test_routes.py`) and the pytest configuration, which brought route coverage to 85% (PR #3). Yasir built the Gemini integration, quiz mode, short answers and deployment. Alex built the database models, migrations, spaced repetition, the study log and CSV import/export.

## What worked

- **Agreeing on names before writing code.** The frontend only works if the form field names and template variables match what the routes send. Because the team shared one project brief with exact names (the form field `text`, and `deck` and `cards` in the templates), my pages worked with Yasir's routes on the first merge, even though we wrote them in separate AI sessions.
- **Tests that run the whole route.** My route tests call the real Flask app with Gemini mocked, so they check the page a user would get, not just one function. That is how they caught a real bug (below).
- **Keeping the frontend simple.** Plain Jinja templates and vanilla JavaScript, served by the same Flask app, meant no build step and nothing extra to deploy.

## What went wrong, and what I learned

- **My tests found a bug no one had noticed.** Nothing created the database tables, so a fresh clone of the repository crashed with `no such table: decks`. Everyone's machine already had a database file, so it only showed up when my tests started from an empty one. The fix was `init_db()` at app startup. I learned that tests starting from a clean state find problems that daily use hides.
- **Several people edited the same pages.** The home page and the deck page were mine, but later features (quiz mode, the deck library) also needed buttons and menus on them. Near the end this created a risk of merge conflicts, and we had to coordinate in the group chat about who was touching `index.html` and `deck.html`. I learned to keep shared pages small and to split features into their own templates, which is what `_deck_list.html` did.
- **Running the app was not obvious.** `python app.py` from inside `backend/` fails with `No module named 'backend'`, because the code imports itself as a package; it has to run from the repository root as `python -m backend.app`. On a Mac, port 5000 is also taken by AirPlay Receiver. Neither appeared in the tests, which create the app directly. I learned that "the tests pass" and "a teammate can run it" are separate checks.
- **Reviews were skipped near the deadline.** Our rule was that a teammate reviews every PR before it merges. In the last week a PR was merged while my review was still in progress. Nothing broke, but the review found small issues (a misleading quota-error message, the deck list disappearing after an error) that then became follow-up work instead of being fixed before the merge.
- **Planning frontend work while the backend was still being built.** Our team worked in parallel, so some pages, like the quiz pages and the dashboard, depended on backend features that were still in progress. The hard part for me was figuring out what I could build right away, like the layout, styling and flip study mode, and what had to wait. I learned to look at what each page depends on before starting, so I could keep making progress without blocking anyone.

## How I used AI, and what I think of it

I used Claude Code to draft the templates, the styling and the route tests, and then to iterate on them. It was fast at producing a complete page or a full set of test cases from a short description, and it was good at explaining why a test failed. It was weaker at knowing what our other code actually did: a test is only useful if it checks the real behaviour, so I reviewed every test before committing it and ran the suite myself. The pattern that worked was to give the AI the project brief and the exact names first, let it draft, then run the code and check it.

One example: when I asked the AI to make a spinning logo, it misunderstood what I wanted. Its first version paused on the SR letters, flipped to the brain, paused again, and flipped back. I wanted it to spin nonstop like a coin. After that, I asked the AI to explain what it understood before building anything, and I approved its plan first. The second version was right. I learned to make the AI confirm its understanding before it starts work.

## What I would do differently

- Write the route tests in the first week, against a clean database, rather than after the pages existed. They found the startup bug, and earlier tests would have found it sooner.
- Plan which features need space on the home and deck pages up front, so several people are not editing the same template at the end.
- Write down how to run the app locally (command, port, `.env` settings) in the README from day one.

## What is left

The frontend covers the home page, the deck library, the deck page, flip-card study mode, quiz mode and short-answer practice. Pages for the progress dashboard, the spaced-repetition rating buttons and CSV import/export are not built yet, though the backend code for them exists and is tested.
