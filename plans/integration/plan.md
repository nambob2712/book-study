# Plan: integration

Status: NOT_STARTED · 2026-10-11 · Author: Claude · Implementer: Codex

> Tóm tắt (VI): Gộp năm làn đã làm xong (so sánh bộ đọc PDF, test khắt khe, tách frontend, active recall,
> mổ xẻ ví dụ) vào một nhánh `integration` dựa trên `main`, xử lý xung đột, và sửa một bài test trình
> duyệt chập chờn. Không thêm tính năng mới.

## Outcome

Branch `integration`, based on `main` at `2e72f6e`, contains all five lanes with every gate green, ready
for Claude to verify in a real browser and fast-forward `main`.

## Merge, in this order

| Branch | Commit | Based on | What it is |
|---|---|---|---|
| `lane/f-parser-compare` | `3065c8b` | `eb68674` | Additive: `scripts/experiments/`, plan records |
| `lane/e-test-hardening` | `71fab1c` | `eb68674` | Fixes in `pdf_ingest.py`, `citations.py`; new tests; `hypothesis` in the test extra |
| `lane/g-frontend-split` | `b0f2cd1` | `eb68674` | `App.tsx` and `StudyPanel.tsx` split into components and hooks; lazy chunks |
| `lane/b2-active-recall` | `2782f6b` | `4f23a3a` | Repeatable answers, free recall, practise-again list, migration 011 |
| `lane/c2-deconstruct` | `34b2a05` | `4f23a3a` | Deconstruct mode, migration 012 |

Do **not** merge `lane/b1-active-recall` or `lane/c1-deconstruct` (rejected attempts).

## Known conflict areas

- The frontend split moved most of `App.tsx` and `StudyPanel.tsx` into new files. The two feature
  branches edited the old files. Port their additions into the split structure, and load the new
  feature views on demand the way the split does for other heavy views. The library page must not pull
  in reader, chat or feature code: report its JavaScript bytes after the merge (it was 337,543 after the
  split alone).
- Both features touch `api.py`, `db.py`, `provider_core.py`, `frontend/src/{api,types,locale}.ts`,
  `styles.css`, `frontend/tests/test_server.py`, `README.md` and `decisions.md`. Keep both sets of changes.
- `main` already changed `styles.css` (current-chapter edge), the brand test, `quiz.py` (feedback and
  follow-up rules, shared grading call) and the providers (text-block reporting for evaluation).
- Migrations keep their numbers: 011 then 012. Extend the migration replay tests from the
  test-hardening branch to cover 10 → 11 → 12 with populated rows.
- If `uv.lock` conflicts, regenerate it; do not hand-edit.

## Also fix

1. **A racy browser test.** In `frontend/tests/book-flow.spec.ts`, "legacy stored language is shown as
   Vietnamese" checks `html[lang]`, which is `vi` in the static HTML, and then counts `.book-row` at
   once. When the book list has not arrived yet it takes the upload path with a PDF the test server
   already holds, and times out. It fails on `main` too under machine load. Wait for the library to
   finish loading (a book row or the empty-state text) before counting. Change only that wait.
2. **Test order.** The first test in `book-flow.spec.ts` expects an empty library. New spec files must
   not run before it and leave books behind, and must pass whether or not earlier tests left books.

## Rules

- Commit on `integration` only: one merge commit per branch plus focused follow-up commits, conventional
  messages, no references to AI tools. Never check out, reset or modify `main` or any `lane/*` branch.
  Never push.
- No real model call (there is no `backend/.env` here). Create a private Python environment and run
  `npm ci`; do not use the main checkout's environments.
- No behavior change beyond what the five branches contain and the two fixes above.
- Do not put plan labels in code, comments, test names or file names. Follow `CLAUDE.md`.

## Acceptance

| # | Evidence |
|---|---|
| I1 | `git log --oneline main..integration` shows the five merges and follow-ups; `main` unchanged |
| I2 | Backend suite passes; count stated and compared with each branch's own count (main 158, test-hardening 159, active recall 150, deconstruct as recorded) |
| I3 | Typecheck and build exit 0; chunk table; library-page JavaScript bytes |
| I4 | Migration replay 1 → 12 with populated rows; backups written |
| I5 | Browser suite: run it if a browser starts; otherwise say so. List every spec file and the order they run in |
| I6 | `git diff --check` clean; no conflict markers anywhere (`git grep -n '^<<<<<<<\|^>>>>>>>'` empty) |
| I7 | `plans/integration/evidence.md` with one section per merge: conflicts met and how each was resolved |
