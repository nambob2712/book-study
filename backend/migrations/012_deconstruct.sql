CREATE TABLE deconstruct_sessions (
    id INTEGER PRIMARY KEY,
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chapter_idx INTEGER NOT NULL,
    page_revision INTEGER NOT NULL,
    language TEXT NOT NULL CHECK (language IN ('vi', 'en')),
    example_text TEXT NOT NULL,
    example_page INTEGER NOT NULL,
    source_kind TEXT NOT NULL CHECK (source_kind IN ('selection', 'candidate')),
    dropped_count INTEGER NOT NULL CHECK (dropped_count BETWEEN 0 AND 4),
    trail_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX deconstruct_sessions_chapter ON deconstruct_sessions(book_id, chapter_idx, id DESC);

CREATE TABLE deconstruct_steps (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES deconstruct_sessions(id) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK (position BETWEEN 1 AND 4),
    kind TEXT NOT NULL CHECK (kind IN ('result', 'parts', 'basis', 'change')),
    question TEXT NOT NULL,
    model_answer TEXT NOT NULL,
    rubric TEXT NOT NULL,
    citation_json TEXT NOT NULL,
    UNIQUE(session_id, position),
    UNIQUE(session_id, kind)
);

CREATE TABLE deconstruct_attempts (
    id INTEGER PRIMARY KEY,
    step_id INTEGER NOT NULL REFERENCES deconstruct_steps(id) ON DELETE CASCADE,
    answer TEXT NOT NULL,
    grade TEXT NOT NULL CHECK (grade IN ('correct', 'partly', 'not_yet')),
    feedback TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX deconstruct_attempts_step ON deconstruct_attempts(step_id, id);
