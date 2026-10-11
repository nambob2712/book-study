CREATE TABLE annotations (
    id INTEGER PRIMARY KEY,
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    page INTEGER NOT NULL CHECK (page > 0),
    kind TEXT NOT NULL CHECK (kind IN ('highlight', 'note')),
    color TEXT NOT NULL CHECK (color IN ('yellow', 'green', 'blue')),
    quote TEXT NOT NULL DEFAULT '',
    rects_json TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(rects_json) AND json_type(rects_json) = 'array'),
    note_body TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL CHECK (source IN ('reader', 'chat_answer')),
    message_id INTEGER REFERENCES messages(id),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK ((source = 'reader' AND message_id IS NULL) OR
           (source = 'chat_answer' AND kind = 'note' AND message_id IS NOT NULL))
);
CREATE INDEX annotations_book_page ON annotations(book_id, page);
CREATE INDEX annotations_book_updated ON annotations(book_id, updated_at DESC, id DESC);

ALTER TABLE llm_calls ADD COLUMN tokens_reasoning INTEGER NOT NULL DEFAULT 0 CHECK (tokens_reasoning >= 0);
ALTER TABLE llm_calls ADD COLUMN reasoning_effort TEXT;
ALTER TABLE llm_calls ADD COLUMN ttft_ms INTEGER CHECK (ttft_ms IS NULL OR ttft_ms >= 0);
