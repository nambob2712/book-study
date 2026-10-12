# Plan: followups (keep tests away from real data, stop tests rewriting evidence)

Status: COMPLETE_WITH_CONCERNS · 2026-10-12 · Author: Claude · Implementer: Codex

> Tóm tắt (VI): Hai sửa lỗi an toàn sau đợt gộp. (1) Chạy bộ test backend đã mở và nâng cấp cơ sở dữ
> liệu thật của người dùng, vì chỉ cần import `app.api` là app được tạo trên dữ liệu thật. (2) Ba bài
> test trình duyệt mới ghi đè ảnh bằng chứng trong `plans/` mỗi lần chạy.

## What happened

On 2026-10-12 Claude ran `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` in the main
checkout after the merge. `backend/app/api.py` ends with `app = create_app()`, so importing the module
(as most test files do) resolved `DATA_DIR` from `backend/.env`, opened the user's real `data/app.db` and
ran the three new migrations on it (version 10 → 13). Nothing was lost: the migration code wrote
`app.db.bak-011` to `-013` first, row counts are unchanged and the integrity check is clean. But a test
run must never touch real data. Before this merge the same import opened the real database on every
test run and simply had nothing to migrate.

## Changes

### P1. Importing the app must not open a database

- Importing `app.api` creates no `Database`, runs no migration and writes nothing. The server still
  starts with the existing command in `scripts/start.sh` (`uvicorn app.api:app`); pick the smallest
  mechanism that keeps that working, and keep `app.api.create_app` and every name tests import.
- Add `backend/tests/conftest.py`: for the whole session `DATA_DIR` points at a temporary directory, and
  the session fails loudly if anything opens the repository's own `data/` directory.
- Evaluation scripts that make real model calls (`scripts/evaluate.py`, `scripts/regenerate_eval_quiz.py`,
  `scripts/eval_support.py`, `scripts/eval_support_v2.py`, and any other under `scripts/` that opens a
  database) refuse to run unless the data directory resolves to `data/real-verification`, as
  `scripts/evaluate_quiz_grading.py` already does. `scripts/backup-study-data.py` is the exception: it
  is meant to read the real database.
- The frontend test server (`frontend/tests/test_server.py`) already uses a temporary directory; confirm
  it and say so.

### P2. Browser tests write evidence only when asked

`retrieval-practice.spec.ts` and `deconstruct-flow.spec.ts` write screenshots into `plans/…/screenshots/`
on every run; check `book-questions.spec.ts` too. Apply the rule the brand test already follows: write
under Playwright's output directory by default, and into `plans/` only when a flag is set. Use one flag
for all specs, `EVIDENCE_SCREENSHOTS=1`, and keep `BRAND_SCREENSHOTS=1` working as an alias.

## Constraints

- Do not open, copy or change the real `data/` directory, `backend/.env`, port 8765 or `~/Applications`.
  No real model call.
- No change to routes, schema, prompts or behavior seen by the learner.
- Do not put plan labels in code, comments, test names or file names. Follow `CLAUDE.md`. No commit or
  push; Claude reviews and commits.

## Acceptance

| # | Evidence |
|---|---|
| F1 | A test that imports `app.api` in a fresh interpreter with a temporary data directory and asserts no database file or backup was created there until the app object is first used |
| F2 | The backend suite passes; the conftest guard is shown to fail when a test deliberately opens the repository's `data/` (demonstrate once, do not leave that test in) |
| F3 | Each real-call evaluation script exits non-zero with a clear message when `DATA_DIR` is unset; fake-provider runs still work |
| F4 | A server smoke start with a temporary `DATA_DIR` on a free test port answers `/api/health`; the process is stopped afterwards |
| F5 | After a plain browser-test build and run attempt, `git status --short plans/` is empty; state whether a browser started |
