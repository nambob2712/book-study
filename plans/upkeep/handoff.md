# Handoff: upkeep

Status: COMPLETE_WITH_CONCERNS · From: Claude (spec) · To: Codex (implementation) · 2026-10-11 · [Evidence](evidence.md)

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

## Result

- Implemented U1–U5 without a commit or push. Changed `scripts/backup-study-data.py` and added `backend/tests/test_backup.py`; split `backend/app/{api,providers,chat}.py` into smaller owning modules while retaining their import paths; reordered `README.md`; changed screenshot output selection in `frontend/tests/brand-theme.spec.ts`; changed the chapter border in `frontend/src/styles.css`; updated `plans/brand-theme/plan.md` and the `Upkeep` decisions in `plans/book-study-mvp/decisions.md`.
- Measured checks: backup tests **8 passed**; backend with two reproduced baseline/environment failures deselected **123 passed, 2 deselected**; frontend typecheck and build exit 0; route order and OpenAPI hash equal `c2a9804`; no missing public names; `git diff --check` clean. See [evidence.md](evidence.md) for commands and outputs.
- Full backend run: **123 passed, 2 failed**. The cache-estimate test fails on `c2a9804` while uptime is under an hour. The fallback-chat test fails on `c2a9804` with an empty temporary offline embedding cache. Existing tests and provider logic were left unchanged under U2's pure-move constraint.
- Brand E2E did not enter the test: Chrome exited with `SIGABRT` in the sandbox. The default and `BRAND_SCREENSHOTS=1` screenshot behaviors, rendered border, and full E2E suite remain to be verified outside this sandbox, as `plan.md` K6 specifies. The real backup command was not run on `data/` or the default destination; Claude runs it after review.
- No routes, request/response shapes, schema, migrations, prompts, model IDs, pricing, ledger or spend-cap behavior were intentionally changed. No real provider call, commit or push was made.
