# Handoff: citation-repair

Status: NOT_STARTED · From: Claude · To: Codex · 2026-10-12

Objective: implement [plan.md](plan.md) and prove its acceptance table.

- This is a git worktree on its own branch, created from `main` at `e320018`. Other Codex sessions work
  in sibling worktrees. Stay inside this worktree; read the main checkout only at paths the plan names.
- There is no `backend/.env` here, so no real model call is possible. Do not create keys.
- Create a private Python environment here (`~/.local/bin/uv venv .venv`, then install the project with
  its `test` extra) and, if you touch the frontend, run `npm ci` in `frontend/`.
- The backend test session already redirects `DATA_DIR` to a temporary directory; keep it that way.
- Ports 8766 and 8767 are shared machine-wide: check they are free before using them, never stop a
  process you did not start. For browser tests set `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`.
- Do not commit or push. Do not put plan labels in code, comments, test names or file names. Follow
  `CLAUDE.md`; record choices in `plans/book-study-mvp/decisions.md`.
- Finish with an `evidence.md` beside this file and a "Result" section here. Final status: `COMPLETE`,
  `COMPLETE_WITH_CONCERNS` or `BLOCKED`.
