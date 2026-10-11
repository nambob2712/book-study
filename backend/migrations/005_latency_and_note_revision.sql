ALTER TABLE llm_calls ADD COLUMN service_tier TEXT;
ALTER TABLE annotations ADD COLUMN page_revision INTEGER NOT NULL DEFAULT 0;
