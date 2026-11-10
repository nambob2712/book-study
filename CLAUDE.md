# Book Study

(formerly Book Keeper and Book Study Assistant)

This directory is a standalone local Git repository for a Mac PDF study app. Read [README.md](README.md) before changing behavior. The accepted MVP scope and acceptance criteria are in [plan.md](plans/book-study-mvp/plan.md); current verification and remaining limits are in [evidence.md](plans/book-study-mvp/evidence.md). Continue work from [handoff.md](plans/book-study-mvp/handoff.md) and record material choices in [decisions.md](plans/book-study-mvp/decisions.md).

## Project layout

- `backend/app/`: FastAPI, PDF parsing, SQLite, retrieval, OpenAI adapter and study jobs.
- `frontend/src/`: React reader and study workspace.
- `backend/tests/`, `frontend/tests/`: focused tests and browser flows.
- `prompts/`: versioned model prompts.
- `scripts/setup.sh`, `scripts/start.sh`: local setup and one-command launch.
- `eval/`: frozen, Codex-authored evaluation questions; do not edit a golden set after its recorded hash freeze. Japanese sets and results are archived evidence only.

## Working rules

- Keep the app local on `127.0.0.1`; preserve the one-chat-per-book and physical-PDF-page citation contracts.
- Plan §17 permits a chapter comprehension-check demo, extended by [active recall](plans/active-recall/plan.md): repeated answers, chapter free recall, and a fixed 3-day review rule. [Book questions](plans/book-questions/plan.md) pair numbered exercises with the book's answer key from included pages and reuse grading and practice. Practice records stay separate from chat. Flashcards, export, growing intervals, scheduling algorithms, and notifications remain non-goals.
- Only selected PDF pages may enter new model context or valid citations. Personal notes are never book evidence.
- Supported providers are OpenAI and Anthropic (Claude Haiku 5.5 is the default; Luna is baseline and fallback). The v7 language decision in `plan.md` §16 supersedes the Japanese parts of §15: Vietnamese is the app default and English supports the thesis demo. Never print, copy, or commit keys or private PDFs. The private `backend/.env` and `data/` are Git-ignored; retain `.env` mode `600`. Check key presence as a boolean.
- The user's private effort settings are ingest `low`, chat `medium`, Think deeper `high`, router `high`; router timeout is 10 seconds. These override the defaults in `.env.example`. Existing completed study maps keep their prior provenance until explicitly reprocessed.
- Use the configured `MAX_SPEND_USD` guard for any real model calls, and label fake-provider checks, real-provider checks, estimates and unmeasured claims distinctly.
- Do not commit or push unless the user explicitly requests it. Do not move this directory while its app server is running.

## Verification

Run `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` for backend changes. For frontend changes, run `npm --prefix frontend run build` and the relevant `npm --prefix frontend run test:e2e` flow. Read the latest checkpoint in `evidence.md` before repeating paid evaluations.
