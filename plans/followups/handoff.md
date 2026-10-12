# Handoff: followups

Status: NOT_STARTED · From: Claude · To: Codex · 2026-10-12

Objective: implement [plan.md](plan.md) and prove F1–F5.

- You work in the main checkout at `fdb602a` or later; the tree was clean when this was written. It holds
  the user's real `data/` and `backend/.env`: leave both alone, and never run the backend suite before P1's
  conftest exists, because importing the app today opens the real database.
- Ports 8766 and 8767 are the browser-test ports; use one of them for the smoke start when free.
- Finish with `plans/followups/evidence.md` and a "Result" section here. Final status: `COMPLETE`,
  `COMPLETE_WITH_CONCERNS` or `BLOCKED`.
