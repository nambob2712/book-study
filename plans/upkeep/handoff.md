# Handoff: upkeep

Status: NOT_STARTED · From: Claude (spec) · To: Codex (implementation) · 2026-10-11

## Objective and non-goals

- Objective: implement [plan.md](plan.md) items U1–U5 and prove K1–K6.
- Non-goals: any feature for learners, any route, schema, prompt or model change, any real model call,
  OCR, 1000-page work, multi-book questions.

## State of the tree

- Baseline commit `c2a9804` ("chore: import Book Keeper project") holds everything as of 2026-10-11
  13:06. The working tree was clean when this handoff was written.
- `.gitignore` now ignores `.pytest_cache/`, `:memory:.ses` and `plans/**/codex-run*.log`.
- Nothing listens on port 8765. `~/Applications` still holds the two old-named apps; Claude installs
  the new ones separately. Do not touch either.
- Claude's review of the brand task is in `plans/brand-theme/review-claude.md`. U4 and U5 come from it.
- While you work, Claude reads code for the v6 and v8 reviews and writes new files only under
  `plans/eval-breadth/` and `eval/`. Do not edit those two locations.

## Facts from inspection

- Migration backups are written by `backend/app/db.py` as `DATA_DIR/app.db.bak-NNN` through
  `connection.backup()`. The real `data/` holds ten of them plus `app.db.bak-before-chapter-fix-20261008`
  and its `-shm`/`-wal` files.
- `DATA_DIR` is resolved in `backend/app/config.py` (`Settings.from_env`), relative to the repo root.
- Importers of the three modules: `backend/app/{quiz,study_jobs,api,chat}.py`, most files in
  `backend/tests/`, `scripts/evaluate.py`, `frontend/tests/test_server.py`. `api.py` imports `chat`
  lazily inside two route handlers.
- Gates at baseline, measured by Claude on 2026-10-10: backend 117 passed; typecheck exit 0; E2E with
  the repository config outside the sandbox: 8 passed, 1 skipped, no retries.

## Exact next action for Codex

1. Read `CLAUDE.md`, [plan.md](plan.md) and this file in full.
2. Do U2 first and run the backend tests before starting anything else, so a failed split is caught
   while it is the only change.
3. Do U1, U4, U5, then U3 last (it documents U1).
4. Run the gates in K6.
5. Write `plans/upkeep/evidence.md` (one section per K item, commands and measured output), add the
   "Upkeep" entries to `plans/book-study-mvp/decisions.md`, and update this file's status line and add
   a "Result" section: files changed, commands and results, open risks.
6. Do not commit or push. Claude reviews in `plans/upkeep/review-claude.md` and commits.

Final status must be one of `COMPLETE`, `COMPLETE_WITH_CONCERNS`, `BLOCKED`.
