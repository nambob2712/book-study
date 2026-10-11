# Handoff: frontend-split

Status: COMPLETE_WITH_CONCERNS · From: Codex · To: Claude · 2026-10-11

Objective: implement [plan.md](plan.md) and prove F1–F5.

## Working conditions

- This directory is a git worktree on its own branch, created from commit `eb68674`. Other Codex sessions
  are working at the same time in the main checkout and in sibling worktrees. Stay inside this worktree.
  Read the main checkout only at the read-only paths named in this file. Never write there.
- There is no `backend/.env` here, so no real model call is possible. Do not create one.
- Ports 8766 and 8767 (browser tests) are shared by every session on this machine. Before a browser run,
  check that both are free; if not, wait and retry for up to ten minutes. Never stop a process you did
  not start.
- Do not commit or push. Claude reviews, commits on this branch and merges.
- Do not put plan labels in code, comments, test names or file names. Follow `CLAUDE.md`.
- Final status in `handoff.md`: `COMPLETE`, `COMPLETE_WITH_CONCERNS` or `BLOCKED`, with a "Result" section
  (files changed, commands and measured results, open risks). Evidence goes in `evidence.md` next to it.

## Environment in this worktree

- `.venv` and `frontend/node_modules` are symlinks to the main checkout. Use them read-only: install and
  remove nothing through them. If a tool fails because of a symlink, replace that symlink with a real
  directory (`npm ci` in `frontend/`) and say so in the evidence.
- For browser tests set `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models` (read-only model cache).
- Baseline measured by Claude on the main checkout: browser suite 8 passed, 1 skipped, no retries.

## Result

- Implemented the split in `frontend/src/App.tsx`, `frontend/src/components/{Library,Workspace,ChatView,StudyPanel,AddBookDialog,EditPagesDialog,LazyErrorBoundary}.tsx`, `frontend/src/book-status.ts`, and `frontend/src/hooks/{useBookRoute,useWorkspaceState,useChatSession,useAnnotations}.ts`. No backend, locale, style, or test source was changed. No dependency, lockfile, commit, or push change.
- Final `typecheck`, `build`, and `git diff --check` passed. App fell from 673 to 218 lines. Initial library JavaScript fell from 1,243,402 to 337,543 bytes (gzip level 9: 373,166 to 106,137). Full chunk table, file counts, and commands are in [evidence.md](evidence.md).
- Static chunk URL audit passed; final local HTTP smoke returned 200 for 13/13 paths on `127.0.0.1:8766`. The test server was stopped.
- **Open validation:** Chrome exited with `SIGABRT` before page load during the existing Playwright suite (8 browser-launch failures, 1 skipped). Claude should run the unchanged suite where Chrome starts and capture a browser request trace to finish F4 and the runtime portion of F5. This run did not observe a live browser flow or prove that no request leaves loopback.
