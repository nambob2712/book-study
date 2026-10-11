# Plan: integration, round 2

Status: COMPLETE_WITH_CONCERNS · 2026-10-12 · Author: Claude · Implementer: Codex. Four merges and local checks are recorded in [evidence.md](evidence.md); the browser suite stopped before UI assertions when Chrome exited at launch. See [handoff.md](handoff.md) for the remaining browser check.

> Tóm tắt (VI): Gộp bốn làn còn lại (active recall, câu hỏi không trùng ý, câu hỏi của sách, mổ xẻ ví dụ)
> vào nhánh `integration`, xử lý xung đột với cấu trúc frontend mới, và cho mọi cổng kiểm tra xanh.

## Where things stand

- You work in a **separate full clone** at `repo/` inside your working directory. Git works normally
  here: merge and commit on branch `integration` in this clone. Its remote `origin` is the user's real
  repository; pushing is disabled and you must not re-enable it. Claude fetches your branch afterwards.
- `integration` at `edd0ee1` already contains `main` plus these branches, merged by Claude without
  conflicts: code-layout (which includes parser-compare and test-hardening), frontend-split and
  selector-fallback. On that state Claude measured: backend suite **237 passed**, typecheck exit 0.
- The racy legacy-language browser test is already fixed on this branch.

## Preflight

Create and delete a scratch branch with one empty commit to confirm git writes work here. If they do
not, stop and report; do not look for another way.

## Merge, in this order

| Branch | Commit | Notes |
|---|---|---|
| `origin/lane/b2-active-recall` | `2782f6b` | Repeatable answers, free recall, practise-again list with the 3-day rule; migration 011 |
| `origin/lane/i-quiz-variety` | `2632cbb` | Question generation avoids overlapping passages; same file as the previous branch's attempt logic |
| `origin/lane/j-book-questions` | `8951d33` | Built on the active-recall branch; its migration is numbered 012 in its own tree |
| `origin/lane/c2-deconstruct` | `34b2a05` | Deconstruct mode; its migration is also numbered 012 |

Do not merge `lane/b1-active-recall` or `lane/c1-deconstruct`.

## Known conflict areas

- **Frontend structure.** `integration` has the split: `App.tsx` is small, and the library, workspace,
  chat and hooks live in their own files, with heavy views loaded on demand. All four branches edited the
  old `App.tsx` and `StudyPanel.tsx`. Port their additions into the split structure and load each new
  feature view on demand. The library page must not pull in reader, chat or feature code: report its
  JavaScript bytes (337,543 after the split alone).
- **Migrations.** Final order: 011 retrieval practice, 012 deconstruct, **013 book questions** (rename the
  book-questions migration and everything that refers to its number). Extend the migration replay tests
  to walk 10 → 11 → 12 → 13 with populated rows and backups.
- **Shared files.** `quiz.py`, `api.py` and the split `api_*.py`, `db.py`, `provider_core.py`,
  `provider_anthropic.py`, `frontend/src/{api,types,locale}.ts`, `styles.css`,
  `frontend/tests/test_server.py`, `README.md`, `CLAUDE.md`, `decisions.md`. Keep every branch's changes.
- **Already on `integration`:** the Settings dialog gained a "reprocess to refresh text" flow, the page
  text builder changed, chapter selection accepts one to five chapters, and `hypothesis` is in the test
  extra.
- **Browser test order.** The first test in `book-flow.spec.ts` expects an empty library. Every new spec
  file must run after it and must pass whether or not earlier tests left books behind.
- If `uv.lock` or `package-lock.json` conflicts, regenerate it; do not hand-edit.

## Rules

- One merge commit per branch plus focused follow-up commits; conventional messages; no references to
  AI tools. No push. No real model call (there is no `backend/.env`).
- No behavior change beyond what the branches contain, except what a conflict forces; say so where it
  happens.
- Create a private Python environment in `repo/` (project with its `test` extra) and run `npm ci`.
- Ports 8766 and 8767 are shared machine-wide: check they are free before a browser run, wait up to ten
  minutes if not, never stop a process you did not start. For browser tests set
  `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`.
- Do not put plan labels in code, comments, test names or file names. Follow `CLAUDE.md`.

## Acceptance

| # | Evidence |
|---|---|
| M1 | `git log --oneline edd0ee1..integration` shows the four merges and follow-ups |
| M2 | Backend suite passes; count stated and compared with each branch's own count |
| M3 | Typecheck and build exit 0; chunk table; library-page JavaScript bytes |
| M4 | Migration replay 1 → 13 with populated rows; backups written; a version-10 database with existing quiz attempts and notes upgrades with nothing lost |
| M5 | Browser suite: run it if a browser starts, otherwise say so. List every spec file in run order |
| M6 | `git diff --check` clean and `git grep -n -E '^(<<<<<<<|>>>>>>>)'` empty |
| M7 | `plans/integration/evidence.md` gains a "Round 2" part with one section per merge: conflicts met and how each was resolved; the handoff gets its final status and a "Result" section |
