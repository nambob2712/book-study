CREATE TABLE books (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    page_count INTEGER NOT NULL CHECK (page_count > 0),
    page_range TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'needs_page_check',
    last_page INTEGER NOT NULL DEFAULT 1 CHECK (last_page > 0),
    chat_model TEXT NOT NULL DEFAULT '',
    ingest_model TEXT NOT NULL DEFAULT '',
    overview_json TEXT,
    chapter_method TEXT,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    opened_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE pages (
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    page INTEGER NOT NULL CHECK (page > 0),
    label TEXT,
    label_uncertain INTEGER NOT NULL DEFAULT 0 CHECK (label_uncertain IN (0, 1)),
    markdown TEXT NOT NULL DEFAULT '',
    included INTEGER NOT NULL DEFAULT 1 CHECK (included IN (0, 1)),
    exclusion_reason TEXT,
    PRIMARY KEY (book_id, page)
);

CREATE TABLE chapters (
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL CHECK (idx >= 0),
    title TEXT NOT NULL,
    page_start INTEGER NOT NULL CHECK (page_start > 0),
    page_end INTEGER NOT NULL CHECK (page_end >= page_start),
    summary_json TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    method TEXT,
    parent_idx INTEGER,
    part INTEGER NOT NULL DEFAULT 1,
    parts INTEGER NOT NULL DEFAULT 1,
    error TEXT,
    PRIMARY KEY (book_id, idx)
);

CREATE TABLE chunks (
    id INTEGER PRIMARY KEY,
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chapter_idx INTEGER NOT NULL,
    page_start INTEGER NOT NULL CHECK (page_start > 0),
    page_end INTEGER NOT NULL CHECK (page_end >= page_start),
    text TEXT NOT NULL,
    embedding BLOB,
    FOREIGN KEY (book_id, chapter_idx) REFERENCES chapters(book_id, idx) ON DELETE CASCADE
);
CREATE INDEX chunks_book_chapter ON chunks(book_id, chapter_idx);
CREATE VIRTUAL TABLE chunks_fts USING fts5(book_id UNINDEXED, text, tokenize='porter unicode61');
CREATE TRIGGER chunks_fts_insert AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, book_id, text) VALUES (new.id, new.book_id, new.text);
END;
CREATE TRIGGER chunks_fts_delete AFTER DELETE ON chunks BEGIN
    DELETE FROM chunks_fts WHERE rowid = old.id;
END;
CREATE TRIGGER chunks_fts_update AFTER UPDATE ON chunks BEGIN
    DELETE FROM chunks_fts WHERE rowid = old.id;
    INSERT INTO chunks_fts(rowid, book_id, text) VALUES (new.id, new.book_id, new.text);
END;

CREATE TABLE glossary (
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    term TEXT NOT NULL,
    definition TEXT,
    page INTEGER,
    also_pages TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (book_id, term)
);

CREATE TABLE messages (
    id INTEGER PRIMARY KEY,
    book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL DEFAULT '',
    citations_json TEXT NOT NULL DEFAULT '[]',
    model_id TEXT,
    status TEXT NOT NULL DEFAULT 'complete',
    scope TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX messages_book_order ON messages(book_id, id);

CREATE TABLE llm_calls (
    id INTEGER PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    task TEXT NOT NULL,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_cached INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    cost_usd TEXT NOT NULL DEFAULT '0',
    latency_ms INTEGER NOT NULL DEFAULT 0,
    book_id TEXT REFERENCES books(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'ok',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX llm_calls_book_order ON llm_calls(book_id, id);

CREATE TABLE llm_cache (
    key TEXT PRIMARY KEY,
    output TEXT NOT NULL,
    model_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
