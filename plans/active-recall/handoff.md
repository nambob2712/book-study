# Handoff: active-recall

Status: NOT_STARTED · From: Claude · To: Codex · 2026-10-11

Objective: implement [plan.md](plan.md) and prove its acceptance table.

## Working conditions

- This directory is a git worktree on its own branch. A second Codex session is building the same plan
  in a sibling worktree, and other sessions work in the main checkout. Stay inside this worktree; never
  read the sibling attempt.
- There is no `backend/.env` here, so no real model call is possible. Use the fake provider. Do not
  create keys.
- Create a private Python environment here (`~/.local/bin/uv venv .venv`, then install the project with
  its `test` extra) and run `npm ci` in `frontend/`. Do not use the main checkout's environments.
- For browser tests set `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`
  (read-only model cache). Ports 8766 and 8767 are shared by every session on this machine: check they
  are free first; if not, wait and retry for up to ten minutes. Never stop a process you did not start.
- Do not commit or push. Do not put plan labels in code, comments, test names or file names. Follow
  `CLAUDE.md`; record choices in `plans/book-study-mvp/decisions.md`.
- Finish with `plans/active-recall/evidence.md` and a "Result" section here (files changed, commands and measured
  results, open risks, what you would do differently). Final status: `COMPLETE`,
  `COMPLETE_WITH_CONCERNS` or `BLOCKED`.
