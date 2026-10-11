ALTER TABLE annotations RENAME TO annotations_old;
ALTER TABLE quiz_attempts RENAME TO quiz_attempts_old;

CREATE TABLE quiz_attempts (
    id INTEGER PRIMARY KEY,
    question_id INTEGER NOT NULL REFERENCES quiz_questions(id) ON DELETE CASCADE,
    stage TEXT NOT NULL CHECK (stage IN ('initial', 'follow_up')),
    parent_attempt_id INTEGER REFERENCES quiz_attempts(id) ON DELETE CASCADE,
    answer TEXT NOT NULL,
    grade TEXT NOT NULL CHECK (grade IN ('correct', 'partly', 'not_yet')),
    feedback TEXT NOT NULL,
    follow_up_question TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK ((stage = 'initial' AND parent_attempt_id IS NULL) OR
           (stage = 'follow_up' AND parent_attempt_id IS NOT NULL)),
    UNIQUE(parent_attempt_id)
);
INSERT INTO quiz_attempts(id, question_id, stage, parent_attempt_id, answer, grade, feedback,
                          follow_up_question, created_at)
SELECT old.id, old.question_id, old.stage,
       CASE WHEN old.stage = 'follow_up' THEN
           (SELECT initial.id FROM quiz_attempts_old AS initial
            WHERE initial.question_id = old.question_id AND initial.stage = 'initial')
       ELSE NULL END,
       old.answer, old.grade, old.feedback, old.follow_up_question, old.created_at
FROM quiz_attempts_old AS old
ORDER BY CASE old.stage WHEN 'initial' THEN 0 ELSE 1 END, old.id;
CREATE INDEX quiz_attempts_question ON quiz_attempts(question_id, id DESC);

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
                        message_id, quiz_attempt_id, created_at, updated_at, page_revision)
SELECT id, book_id, page, kind, color, quote, rects_json, note_body, source,
       message_id, quiz_attempt_id, created_at, updated_at, page_revision FROM annotations_old;
DROP TABLE annotations_old;
DROP TABLE quiz_attempts_old;
CREATE INDEX annotations_book_page ON annotations(book_id, page);
CREATE INDEX annotations_book_updated ON annotations(book_id, updated_at DESC, id DESC);

CREATE TABLE chapter_recall_attempts (
    id INTEGER PRIMARY KEY,
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chapter_idx INTEGER NOT NULL,
    page_revision INTEGER NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('vi', 'en')),
    source_fingerprint TEXT NOT NULL,
    answer TEXT NOT NULL,
    results_json TEXT NOT NULL CHECK (json_valid(results_json) AND json_type(results_json) = 'array'),
    contradictions_json TEXT NOT NULL CHECK (json_valid(contradictions_json) AND json_type(contradictions_json) = 'array'),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX chapter_recall_book_chapter ON chapter_recall_attempts(book_id, chapter_idx, id DESC);

CREATE TABLE practice_reminders (
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('question', 'chapter')),
    item_id INTEGER NOT NULL,
    PRIMARY KEY (book_id, kind, item_id)
);
