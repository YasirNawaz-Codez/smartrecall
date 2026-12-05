# Final Reflection: Alex Du

CSCI 4397/6397 Software Engineering and AI, Fall 2026. Project: SmartRecall.

## What I built and what I was responsible for

I was responsible for the data side of the app. That was the database schema, the deck and card models, and the tests for them. Later I added the study log, a schema migration that upgrades older databases without losing decks, spaced repetition (rate a card Easy, Medium or Hard and it comes back in 4, 2 or 1 days), CSV export and import, and the progress dashboard. In my last PR I added the routes, buttons and pages that connect those features to the app.

Yasir led the team and built the Gemini integration (flashcard generation, quiz questions, short-answer grading), the quiz pages, and the deployment on Render with Docker and CI. Moustapha built the frontend: the shared layout and styling, the flip study mode, and the route tests.

## What worked

The shared spec worked best. Each of us used a separate AI chat, but we all started by supplying the AI with the same spec, so my function names matched what Yasir's routes called. Testing was the other strength. I listed every branch in each function and wrote a test for it, and the suite is now 394 tests at about 99% coverage. The reviews worked too. Everyone did what they were assigned, even when jobs pushed some PRs close to the deadline.

## What went wrong, and what I learned

My background is data science, so I have minimal experience with software engineering and app development. The hardest part was seeing the whole pipeline: how routes, services, models, the database and templates connect. Git was confusing at first. I had no repo set up, Python wasn't found in my terminal, and a folder wouldn't delete during a pull (probably OneDrive). After a few tries I could branch, pull, test and open a PR.

Four AI problems stand out. My tests caught the first three:

- **Wrong row numbers in CSV errors.** The first version of my CSV import counted rows by splitting the file on line breaks. A quoted field that contained a line break threw the count off, so an error could point to the wrong row. A test caught it, and we fixed it by switching to Python's `csv.reader`, which understands quoted fields.
- **A bad rating could crash the app.** My first rating code assumed the rating would always be a string. A request that sent a number or nothing at all raised an error instead of returning a clear message. Testing bad input exposed it, and we added a check that returns a 400 with a message.
- **A test that broke on purpose.** When I added the `question_type` and `options` columns, an existing test that checked the exact fields of a card failed. That was expected, but I still had to check that the new fields were intended before I changed the test. The lesson was to treat a failing test as a question ("is the code wrong or the test?") instead of only as an error.
- **The AI didn't remember the whole project.** I assumed Claude would keep the full context of our chat from start to finish. It doesn't. Long chats get compressed, so details from early on, such as exactly what happened when I first built the models and schema, weren't available later. I had no record of my own to fill the gap.

The whole team also ran into a limit with Gemini, the AI inside the app. Its free tier allows only about 20 requests per day per model, and during busy periods it answers `503 UNAVAILABLE`. Retrying doesn't help once the daily quota is used up. That limits how much we can test and demo with the live API. Yasir handled it by adding retries and a timeout, showing a clear message for quota errors, and switching to a smaller model through a setting. It also showed that our mocked tests can't reveal how the real service fails.

The lesson from the first three: the AI's code looked fine until a test pushed on it. Tests that try bad input and edge cases found more than tests of the normal path.

## How I used AI, and what I think of it

I used Claude in chat for almost everything. It was best at drafting a complete first version quickly and at helping me write tests. It was weakest where it had no view of the real project, such as the current repo and what teammates had changed. I only used one development tool, so I can't rank several, but Moustapha used Claude Code, which works inside the repo, and I'd like to try it for that reason. The most useful habit I picked up was being as specific as I can and pasting in the real context. I also got better at reading AI output that sounds jargony, by asking what each piece is for.

My main criticism is that AI sounds equally confident when it's right and when it's wrong. The CSV and rating bugs both came in code that read fine, and the only thing that exposed them was a test. It also tends to do more than you ask. When I wanted only spaced repetition and CSV, the first bundle also carried code from features we share, and I only noticed because I asked what was in it. And its explanations can be long and full of jargon, which makes it harder to tell what is actually important. I treat it as a fast first draft that I still have to check, not as something I can trust.

## What I would do differently

- **Agree on who builds the page for each feature at the start.** For features that need both backend code and a page, like spaced repetition and CSV, we should have decided who did which part. My services were finished and tested well before they had buttons or pages.
- **Use a second AI to check the first.** I'd have one model write the code and tests, then ask a different model to review them or write its own tests. It wouldn't replace running the code, but it could catch mistakes the first model missed, like the CSV and rating bugs, before they reach a PR.
- **Keep an audit log from the very beginning.** I'd write down each problem and fix as it happens, in a file I keep myself, not in the chat. The AI can't be counted on to remember it later.

## What is left

As far as the product we agreed on goes, the app is practically finished. Once my PR is merged, every feature in our plan is in the app: generating flashcards and quizzes, the deck library, flip study mode, spaced repetition ratings, the progress dashboard and CSV import and export. The live site on Render also needs a manual redeploy to show my last additions.

What I would improve next, using what we already know about the app's limits:

- **Keep the data.** The free Render host's disk isn't persistent, so saved decks can disappear after a restart. A hosted database or a persistent disk would fix that.
- **Polish the dashboard.** It's a simple placeholder, so Moustapha could restyle it, and it could show more, such as progress per deck.
- **Smoother deployment.** Deploys on Render are manual, so turning on auto-deploy would put merged fixes on the live site without an extra step.
- **Lift Gemini's limits.** The free tier allows only about 20 requests a day per model. We could move to a paid tier, or try a self-hosted open-source model, which has no provider cap. It would need hardware able to run it, and we'd have to check that its flashcards are as good.
- **Check the AI's content.** Generated flashcards aren't fact-checked, so a student still has to verify them against their notes.
