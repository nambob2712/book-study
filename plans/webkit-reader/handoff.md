# Handoff: webkit-reader

Status: NOT_STARTED · From: Claude · To: Codex · 2026-10-12

Objective: implement [plan.md](plan.md) and prove W1–W5. This blocks the user's main way of using the
app, so keep the change small and finish it before anything optional.

- You work in the main checkout. Three other sessions work in sibling worktrees and do not touch this
  tree. The user's app and its server are running on port 8765: do not stop or restart them.
- The backend test session already runs on a temporary data directory.
- Finish with `plans/webkit-reader/evidence.md` and a "Result" section here. Final status: `COMPLETE`,
  `COMPLETE_WITH_CONCERNS` or `BLOCKED`.
