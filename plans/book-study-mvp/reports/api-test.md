# API test report — 2026-10-08

Scope: local FastAPI contract with temporary SQLite storage, generated PDF files parsed by the real PDF pipeline, a fake LLM provider, and a deterministic local embedder. No provider network request or real API key was used.

Command: `.venv/bin/python -m pytest -q backend/tests`

Result: 35 passed. The output included dependency and FastAPI `on_event` deprecation warnings; no test failed.

Verified through `backend/tests/test_api.py`:

- Upload, page suggestion, estimate, creation, indexing, chat SSE, valid and unverified citations, duplicate PDF hash, and persisted chat after rebuilding the app with the same database.
- Two books keep separate chat histories.
- Per-book page and chat-model settings, app default-model settings after restart, and page-range edits. A citation to a newly excluded page is returned as unverified.
- Settings reports whether a provider key is configured without returning its value.
- A scanned PDF shows a warning; starting with no readable selected pages is rejected without creating a book.

Limits: These tests do not verify browser citation clicks, a machine reboot, or any real-provider model response or cost. Those require separate M2/M4 evidence.
