# Book Study

Local macOS and web workspace for reading English text-layer PDFs with grounded AI chat, study maps, notes, and retrieval practice. Read [README.md](README.md) and [docs/architecture.md](docs/architecture.md) before changing behavior; key design trade-offs are in [docs/decisions.md](docs/decisions.md) and measured results in [docs/evaluation.md](docs/evaluation.md).

## Project layout

- `backend/app/`: FastAPI routes, PDF ingestion, SQLite storage, hybrid retrieval, provider adapters, study jobs, and practice flows.
- `backend/migrations/`: Numbered SQLite schema migrations (`001`–`013`).
- `backend/tests/`: Offline pytest suite using temporary data directories and `FakeProvider`.
- `frontend/src/`: React 19 + TypeScript + Vite reader and study workspace (`pdfjs-dist`, Radix UI, Tailwind CSS).
- `frontend/tests/`: Playwright E2E, accessibility, and keyboard tests against a fake-provider fixture server.
- `macos/`: Native macOS `WKWebView` wrapper (`BookStudyApp.swift`) and app icon.
- `prompts/`: Versioned model prompts.
- `scripts/`: Setup, launch, macOS app installer, SQLite backup, WebKit smoke check, and evaluation runners.
- `eval/`: Frozen English golden evaluation sets and SHA-256 checksums. Never edit a frozen golden file after its checksum is recorded.

## Core invariants

- **Local-only:** Keep the server bound to `127.0.0.1` and reject non-loopback `Host` headers.
- **Selected-pages boundary:** Excluded PDF pages must never enter indexing, model prompts, or valid citations.
- **Physical-page citations:** Citations map to 1-based physical PDF pages inside the selected set; printed labels are display metadata only.
- **One chat per book:** Books deduplicate by PDF SHA-256 hash. Practice records (quizzes, free recall, book exercises, worked-example deconstructions) stay separate from book chat.
- **Notes separation:** Personal notes and highlights are never treated as citable book evidence.
- **English-only:** UI, prompts, and new study maps are English-only. Existing saved non-English study maps still render with an explicit reprocess action.
- **Secrets and spend:** Never print, copy, or commit API keys, `backend/.env`, `data/`, or PDFs. Keep `backend/.env` at mode `600`. Enforce `MAX_SPEND_USD` on all real-provider calls, and distinguish fake-provider checks, estimates, and real-API measurements clearly.
- **Git hygiene:** Do not commit or push unless explicitly requested. Do not move the repo directory while the app server is running.

## Verification

```sh
PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run test:e2e
python3 scripts/webkit-smoke.py
```

Backend tests isolate `DATA_DIR` to temporary directories and block access to `data/`. Evaluation scripts targeting real models require `DATA_DIR=./data/real-verification`.
