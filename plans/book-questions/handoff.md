# Handoff: book-questions

Status: BLOCKED at browser verification · From: Claude · To: Codex · 2026-10-11

Objective: implement [plan.md](plan.md) and prove its acceptance table.

## Working conditions

- This is a git worktree on its own branch. Other Codex sessions work in sibling worktrees and in the
  main checkout at the same time. Stay inside this worktree; read the main checkout only at the paths
  named in the plan, and never write there.
- There is no `backend/.env` here, so no real model call is possible. Do not create keys.
- Create a private Python environment here (`~/.local/bin/uv venv .venv`, then install the project with
  its `test` extra) and, if you touch the frontend, run `npm ci` in `frontend/`. Do not use the main
  checkout's environments.
- Ports 8766 and 8767 (browser tests) are shared by every session on this machine: check they are free
  first, wait up to ten minutes if not, never stop a process you did not start. For browser tests set
  `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`.
- Do not commit or push. Do not put plan labels in code, comments, test names or file names. Follow
  `CLAUDE.md`; record choices in `plans/book-study-mvp/decisions.md`.
- Finish with an `evidence.md` beside this file and a "Result" section here (files changed, commands and
  measured results, open risks). Final status: `COMPLETE`, `COMPLETE_WITH_CONCERNS` or `BLOCKED`.

## Result

Final status: **BLOCKED** at the required browser gate. The feature is implemented in this worktree;
[evidence.md](evidence.md) records each acceptance item, real-book counts, commands and limits.

- Finder and grading: `backend/app/book_questions.py`, `backend/app/book_question_service.py`,
  `backend/app/api_settings_quiz.py`, `backend/app/api_books.py`, `backend/app/library.py`,
  `backend/app/study_jobs.py`, `backend/app/db.py`, `backend/app/practice.py`,
  `backend/app/api_models.py`, and integration migration **`013_book_questions.sql`**. Existing ready books scan
  lazily; page edits and chapter rebuilds refresh pairs. Migration 013 backs up the prior database.
- Reader and fake-provider flow: `frontend/src/components/BookQuestionsView.tsx` plus Chapter,
  Practice, Notes, API, type, localization and style integration; new finder/backend/browser tests
  and a synthetic PDF endpoint in `frontend/tests/test_server.py`.
- Documentation: `README.md`, `CLAUDE.md`, `plans/book-study-mvp/decisions.md`, this handoff,
  the plan status, and `evidence.md`.
- Final local gates: backend **166 passed**; frontend typecheck and build passed; `git diff --check`
  passed. Offline ATBS run found **208 pairs** across 18 chapters and all 208 answer excerpts in
  their physical answer-page text; Think Python offered **0**. No real model call was made.
- Browser suite was attempted with `FASTEMBED_CACHE_PATH=... npm --prefix frontend run test:e2e`:
  **10 failed at Chrome launch (`SIGABRT`), 1 skipped, 0 UI assertions observed**. Re-run in a
  browser-capable environment before accepting J4/J5 or claiming visual highlight. The HTTP
  fake-provider smoke is backend evidence only. Vite emitted a large-chunk warning.
- Integration assigned book questions migration **013** after deconstruct migration 012. The private PDF was read in place
  and never copied to the feature worktree. The original lane made no commit or push during its verification run.
