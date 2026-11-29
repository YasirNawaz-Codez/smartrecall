-- SmartRecall schema. This file always describes the LATEST schema, so a new
-- database is created at the latest version directly. Databases created by
-- an older version of the app are upgraded by backend/models/migrations.py.
-- When you change this file, add a matching migration step there and bump
-- LATEST_SCHEMA_VERSION (and the PRAGMA at the bottom of this file).

CREATE TABLE decks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deck_id INTEGER NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    difficulty TEXT DEFAULT 'medium',
    next_review_date TIMESTAMP,
    question_type TEXT NOT NULL DEFAULT 'flashcard',
    options TEXT,
    FOREIGN KEY (deck_id) REFERENCES decks(id)
);

-- One row per studied card: a spaced-repetition rating ('review') or a
-- scored quiz answer ('quiz'). Feeds the progress dashboard.
CREATE TABLE study_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id INTEGER NOT NULL,
    activity TEXT NOT NULL CHECK (activity IN ('review', 'quiz')),
    correct INTEGER,
    rating TEXT,
    studied_at TIMESTAMP NOT NULL,
    FOREIGN KEY (card_id) REFERENCES cards(id)
);

PRAGMA user_version = 2;
