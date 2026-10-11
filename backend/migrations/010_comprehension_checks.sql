CREATE TABLE quiz_generations (
    id INTEGER PRIMARY KEY,
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chapter_idx INTEGER NOT NULL,
    page_revision INTEGER NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('vi', 'en')),
    dropped_count INTEGER NOT NULL DEFAULT 0 CHECK (dropped_count BETWEEN 0 AND 3),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX quiz_generations_chapter ON quiz_generations(book_id, chapter_idx, id DESC);

CREATE TABLE quiz_questions (
    id INTEGER PRIMARY KEY,
    generation_id INTEGER NOT NULL REFERENCES quiz_generations(id) ON DELETE CASCADE,
    level TEXT NOT NULL CHECK (level IN ('recall', 'explain', 'apply')),
    question TEXT NOT NULL,
    model_answer TEXT NOT NULL,
    rubric TEXT NOT NULL,
    citation_json TEXT NOT NULL,
    UNIQUE(generation_id, level)
);

CREATE TABLE quiz_attempts (
    id INTEGER PRIMARY KEY,
    question_id INTEGER NOT NULL REFERENCES quiz_questions(id) ON DELETE CASCADE,
    stage TEXT NOT NULL CHECK (stage IN ('initial', 'follow_up')),
    answer TEXT NOT NULL,
    grade TEXT NOT NULL CHECK (grade IN ('correct', 'partly', 'not_yet')),
    feedback TEXT NOT NULL,
    follow_up_question TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE(question_id, stage)
);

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
    source TEXT NOT NULL CHECK (source IN ('reader', 'chat_answer', 'quiz_answer')),
    message_id INTEGER REFERENCES messages(id),
    quiz_attempt_id INTEGER REFERENCES quiz_attempts(id),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    page_revision INTEGER NOT NULL DEFAULT 0,
    CHECK ((source = 'reader' AND message_id IS NULL AND quiz_attempt_id IS NULL) OR
           (source = 'chat_answer' AND kind = 'note' AND message_id IS NOT NULL AND quiz_attempt_id IS NULL) OR
           (source = 'quiz_answer' AND kind = 'note' AND message_id IS NULL AND quiz_attempt_id IS NOT NULL))
);
INSERT INTO annotations(id, book_id, page, kind, color, quote, rects_json, note_body, source,
                        message_id, created_at, updated_at, page_revision)
SELECT id, book_id, page, kind, color, quote, rects_json, note_body, source,
       message_id, created_at, updated_at, page_revision FROM annotations_old;
DROP TABLE annotations_old;
CREATE INDEX annotations_book_page ON annotations(book_id, page);
CREATE INDEX annotations_book_updated ON annotations(book_id, updated_at DESC, id DESC);
