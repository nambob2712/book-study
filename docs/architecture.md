# Architecture

Book Study is a local-first web and macOS desktop application for reading English text-layer PDFs alongside grounded AI assistance, study maps, annotations, and retrieval practice.

## High-level topology

```mermaid
flowchart LR
  UI["React + pdf.js UI<br/>(browser or macOS WKWebView)"] --> API["FastAPI server<br/>(127.0.0.1 only)"]
  API --> DB["SQLite WAL (data/app.db)<br/>+ FTS5 + BGE-small-en vectors"]
  API --> PDF["PyMuPDF / pymupdf4llm<br/>(data/books/&lt;sha256&gt;.pdf)"]
  API --> LLM["Anthropic / OpenAI APIs<br/>(budget guard + ledger)"]
```

## Core invariants

1. **Loopback-only server.** The backend binds to `127.0.0.1` (default port `8765`) and rejects requests whose `Host` header is not `127.0.0.1` or `localhost`.
2. **Selected-pages boundary.** Users pick exact physical PDF pages before ingestion (and can edit them later). Excluded pages never enter chunk indexing, model prompts, or valid citations.
3. **Physical-page citations.** Citations always resolve to 1-based physical PDF pages inside the selected set; printed page labels are displayed alongside them when detected.
4. **One chat per book.** Books are deduplicated by PDF SHA-256 hash so re-opening the same file restores its reading state, chat history, notes, and study map.
5. **Notes are not book evidence.** Personal notes and highlights are stored separately and may be passed as learner context on relevant pages, never as citable book passages.
6. **Hard spend guard.** Every real-provider call reserves a conservative cost bound against `MAX_SPEND_USD` before issuing a network request, and logs actual billed usage in `llm_calls`.

## Backend modules (`backend/app/`)

- **HTTP API (`api.py`, `api_books.py`, `api_chat.py`, `api_settings_quiz.py`, `api_deconstruct.py`, `api_models.py`):** FastAPI routes for library management, PDF streaming, study-job control, SSE chat streaming, annotations, comprehension checks, free recall, book exercises, example deconstruction, and settings.
- **PDF ingestion (`pdf_ingest.py`, `pdf_code_layout.py`, `library.py`):** Extracts per-page Markdown with `pymupdf` and `pymupdf4llm`, restores fixed-pitch code indentation where unambiguous, detects printed page labels and chapter boundaries from PDF outlines or headings, and stores source PDFs under `data/books/<sha256>.pdf`.
- **Persistence (`db.py`, `db_base.py`, `db_books.py`, `db_chat.py`, `db_practice.py`, `db_ledger.py`, `backend/migrations/001–013`):** SQLite in WAL mode with tracked numbered migrations and pre-migration backups (`app.db.bak-NNN`). Stores books, pages, chunks, chapters, study maps, chat messages, annotations, practice records, response cache, and the LLM spend ledger.
- **Hybrid retrieval (`retrieval.py`):** Combines SQLite FTS5 (`porter unicode61`) with local `fastembed` (`BAAI/bge-small-en-v1.5`) embeddings cached under `data/models/`, fused with Reciprocal Rank Fusion (RRF).
- **Study map jobs (`study_jobs.py`, `study_map.py`):** Background per-chapter summarization, key-point extraction, glossary terms, and book-level overview with resumable progress and explicit cost estimates before paid runs.
- **Chat routing and answering (`chat_routing.py`, `chat_context.py`, `chat_claude.py`, `chat_service.py`, `citations.py`, `citation_repair.py`):**
  - Routes each question to `selection`, `chapter`, or `book` scope using deterministic rules plus an optional classifier fallback.
  - **Retrieved branch** (`selection`/`chapter`): supplies top-ranked chunks from selected pages (anchored by any highlighted selection) with Anthropic Citations API or OpenAI structured grounding.
  - **Book branch** (`book`): defaults to `BOOK_BRANCH_MODE=select`, selecting 1–5 relevant chapters from saved chapter summaries before sending only their included pages as a citable document. If selection fails, counts prompt tokens and falls back to the full selected book only when within `BOOK_FALLBACK_WHOLE_MAX_TOKENS` (default `150,000`), otherwise falls back to hybrid retrieval. Setting `BOOK_BRANCH_MODE=whole` explicitly sends all selected pages with 1-hour prompt caching.
  - **Post-answer citation repair (`citation_repair.py`):** For completed Claude answers, optionally adds a citation for unique ≥8-word verbatim runs found in allowed pages and extends citations across a page boundary when the next allowed page clearly continues the quoted sentence or list.
- **Retrieval practice (`quiz.py`, `recall.py`, `practice.py`, `book_questions.py`, `book_question_service.py`, `deconstruct.py`, `deconstruct_candidates.py`, `deconstruct_store.py`):**
  - Generated chapter comprehension checks (recall / explain / apply via Sonnet Citations API + Haiku passage-support filter and Haiku grading, with 5-minute chapter document caching).
  - Chapter free recall graded against saved chapter key points.
  - Deterministic extractor for numbered `Practice Questions` / `Review Questions` paired with book answer keys.
  - Worked-example deconstruction (3–4 ordered steps verified against source citations).
  - Fixed local 3-day review queue across weak quiz, recall, and book-question items.
- **Providers (`provider_core.py`, `provider_anthropic.py`, `provider_requests.py`, `model_catalog.py`, `config.py`):** Unified Anthropic (`claude-haiku-5-5`, `claude-sonnet-5-5`) and OpenAI (`gpt-6-luna`, `gpt-6-sol`) adapters plus a local `FakeProvider` for offline tests.

## Frontend (`frontend/src/`)

- React 19 + TypeScript + Vite single-page app using `react-pdf` (`pdfjs-dist`), Radix UI primitives, and Tailwind CSS v4.
- Split reader + study workspace with fit-page zoom (50%–300%), trackpad pinch-to-zoom, reading mode (`⌘\`), citation chip jump and PDF text-layer highlight, notes/highlights, and light/neutral-dark themes.
- Local-only assets (including bundled Dancing Script font under `frontend/third-party-licenses/dancing-script-OFL.txt`); no external font or telemetry requests.

## macOS desktop wrapper (`macos/` and `scripts/`)

- `scripts/install-mac-apps.sh` compiles `macos/BookStudyApp.swift` into `~/Applications/Book Study.app` (WKWebView window, native menus, file picker, zoom persistence, quit guard while jobs run) and `Stop Book Study.app`.
- Logs write to `~/Library/Logs/BookStudy/app.log` (falling back to legacy `~/Library/Logs/BookStudyAssistant/app.log` if already present).

## Operations: setup, backup, and recovery

- **Setup:** `scripts/setup.sh` creates `backend/.env` with mode `600` (never overwriting existing keys), sets up `.venv` via `uv`, and installs frontend packages.
- **Backup:** `.venv/bin/python scripts/backup-study-data.py` uses SQLite's online backup API, verifies `PRAGMA integrity_check` and schema version, writes snapshots to `~/Documents/Book Study Backups` (or `BOOK_STUDY_BACKUP_DIR`, falling back to `BOOK_KEEPER_BACKUP_DIR` / `~/Documents/Book Keeper Backups` for existing installs), and keeps the latest `BOOK_STUDY_BACKUP_KEEP` snapshots (default `5`) plus 3 numbered migration backups in `data/`.
- **Restore:** Quit the app, set aside `data/app.db` (and any `-wal`/`-shm` files), copy a verified snapshot to `data/app.db`, and restart. Keep `data/books/` separately because SQLite snapshots do not contain source PDFs.
