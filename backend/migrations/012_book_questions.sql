ALTER TABLE books ADD COLUMN book_questions_scanned_revision INTEGER;

CREATE TABLE book_questions (
    id INTEGER PRIMARY KEY,
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chapter_idx INTEGER NOT NULL CHECK (chapter_idx > 0),
    chapter_number TEXT NOT NULL,
    number INTEGER NOT NULL CHECK (number > 0),
    question TEXT NOT NULL,
    question_page INTEGER NOT NULL CHECK (question_page > 0),
    model_answer TEXT NOT NULL,
    answer_page INTEGER NOT NULL CHECK (answer_page > 0),
    cited_text TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    UNIQUE(book_id, fingerprint)
);
CREATE INDEX book_questions_chapter ON book_questions(book_id, chapter_idx, active, number);

CREATE TABLE book_question_attempts (
    id INTEGER PRIMARY KEY,
    question_id INTEGER NOT NULL REFERENCES book_questions(id) ON DELETE CASCADE,
    stage TEXT NOT NULL CHECK (stage IN ('initial', 'follow_up')),
    parent_attempt_id INTEGER REFERENCES book_question_attempts(id) ON DELETE CASCADE,
    answer TEXT NOT NULL,
    grade TEXT NOT NULL CHECK (grade IN ('correct', 'partly', 'not_yet')),
    feedback TEXT NOT NULL,
    follow_up_question TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK ((stage = 'initial' AND parent_attempt_id IS NULL) OR
           (stage = 'follow_up' AND parent_attempt_id IS NOT NULL)),
    UNIQUE(parent_attempt_id)
);
CREATE INDEX book_question_attempts_question ON book_question_attempts(question_id, id DESC);

ALTER TABLE annotations RENAME TO annotations_old;
CREATE TABLE annotations (
    id INTEGER PRIMARY KEY,
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    page INTEGER NOT NULL CHECK (page > 0),
    kind TEXT NOT NULL CHECK (kind IN ('highlight', 'note')),
    color TEXT NOT NULL CHECK (color IN ('yellow', 'green', 'blue')),
    quote TEXT NOT NULL DEFAULT '',
    rects_json TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(rects_json) AND json_type(rects_json) = 'array'),
    note_body TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL CHECK (source IN ('reader', 'chat_answer', 'quiz_answer', 'book_question_answer')),
    message_id INTEGER REFERENCES messages(id),
    quiz_attempt_id INTEGER REFERENCES quiz_attempts(id),
    book_question_attempt_id INTEGER REFERENCES book_question_attempts(id),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    page_revision INTEGER NOT NULL DEFAULT 0,
    CHECK ((source = 'reader' AND message_id IS NULL AND quiz_attempt_id IS NULL AND book_question_attempt_id IS NULL) OR
           (source = 'chat_answer' AND kind = 'note' AND message_id IS NOT NULL AND quiz_attempt_id IS NULL AND book_question_attempt_id IS NULL) OR
           (source = 'quiz_answer' AND kind = 'note' AND message_id IS NULL AND quiz_attempt_id IS NOT NULL AND book_question_attempt_id IS NULL) OR
           (source = 'book_question_answer' AND kind = 'note' AND message_id IS NULL AND quiz_attempt_id IS NULL AND book_question_attempt_id IS NOT NULL))
);
INSERT INTO annotations(id, book_id, page, kind, color, quote, rects_json, note_body, source,
                        message_id, quiz_attempt_id, created_at, updated_at, page_revision)
SELECT id, book_id, page, kind, color, quote, rects_json, note_body, source,
       message_id, quiz_attempt_id, created_at, updated_at, page_revision FROM annotations_old;
DROP TABLE annotations_old;
CREATE INDEX annotations_book_page ON annotations(book_id, page);
CREATE INDEX annotations_book_updated ON annotations(book_id, updated_at DESC, id DESC);

ALTER TABLE practice_reminders RENAME TO practice_reminders_old;
CREATE TABLE practice_reminders (
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('question', 'book_question', 'chapter')),
    item_id INTEGER NOT NULL,
    PRIMARY KEY (book_id, kind, item_id)
);
INSERT INTO practice_reminders(book_id, kind, item_id)
SELECT book_id, kind, item_id FROM practice_reminders_old;
DROP TABLE practice_reminders_old;
