# Handoff: code-layout

Status: COMPLETE_WITH_CONCERNS · From: Codex · To: Claude · 2026-10-11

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

Implementation and frozen measurements are recorded in [evidence.md](evidence.md). All twelve numeric thresholds in [plan.md](plan.md) pass. ATBS standalone code lines improved **117/341 → 307/341** and indented lines **0/285 → 240/285**; Think remains **373/380** and **124/125**. Quote match and retrieval did not fall on either book. The same measurement script and inputs were used; no private PDF or real model call was made.

Changed files: `backend/app/pdf_ingest.py`, `backend/app/db.py`, `backend/app/api.py`, `backend/app/api_books.py`, `backend/app/api_settings_quiz.py`, `backend/tests/test_pdf_ingest.py`, `backend/tests/test_api.py`, `frontend/src/components/SettingsDialog.tsx`, `frontend/src/locale.ts`, `frontend/tests/book-flow.spec.ts`, `README.md`, `plans/book-study-mvp/decisions.md`, this handoff, [plan.md](plan.md), and [evidence.md](evidence.md). No commit or push.

Verification: `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` **216 passed**; parser comparison unit tests **5 passed**; `npm run build` passed; `uv pip check` found 55 compatible packages. The final reprocess transaction had an independent read-only in-session review with no remaining concrete finding. A SQLite abort-trigger test proves rollback of the old book state; other API tests cover same-model refresh, stale-chunk prevention, resume and simultaneous page edits.

Open concern: the added Playwright Settings flow did not execute because both installed Chrome and Playwright Chromium aborted at launch with a macOS Mach-port permission error. The available computer-use service had no browser. Run that flow and inspect its screenshot in a browser-capable environment. The separate Claude Code review under the shared contract remains a next-owner review step, not a claimed completed check. Existing library books receive the repaired text only when the user explicitly reprocesses them after seeing the model-cost estimate.
