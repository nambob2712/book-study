# Handoff: book-questions

Status: NOT_STARTED · From: Claude · To: Codex · 2026-10-11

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
