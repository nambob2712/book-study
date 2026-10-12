# Handoff: followups

Status: COMPLETE_WITH_CONCERNS · From: Codex · To: Claude · 2026-10-12

Objective: implement [plan.md](plan.md) and prove F1–F5.

- You work in the main checkout at `fdb602a` or later; the tree was clean when this was written. It holds
  the user's real `data/` and `backend/.env`: leave both alone, and never run the backend suite before P1's
  conftest exists, because importing the app today opens the real database.
- Ports 8766 and 8767 are the browser-test ports; use one of them for the smoke start when free.
- Finish with `plans/followups/evidence.md` and a "Result" section here. Final status: `COMPLETE`,
  `COMPLETE_WITH_CONCERNS` or `BLOCKED`.

## Result

Status: COMPLETE_WITH_CONCERNS

- Implemented lazy `app.api` initialization, a session-wide temporary backend test `DATA_DIR` with a real-data open guard, explicit isolated-data checks for real evaluation entry points, and opt-in evidence screenshots through `EVIDENCE_SCREENSHOTS=1` (`BRAND_SCREENSHOTS=1` remains an alias). Fake quiz grading now uses a temporary database when run from its CLI. Updated the README instructions. No routes, schema, prompts, or learner-visible behavior were intentionally changed.
- Changed files: `README.md`, `backend/app/api.py`, `backend/tests/conftest.py`, `backend/tests/test_api_import.py`, `backend/tests/test_eval_data_guard.py`, `frontend/tests/brand-theme.spec.ts`, `frontend/tests/capture-v7.spec.ts`, `frontend/tests/deconstruct-flow.spec.ts`, `frontend/tests/retrieval-practice.spec.ts`, `frontend/tests/screenshot-directory.ts`, `frontend/tests/test_server.py`, `scripts/eval_data_guard.py`, `scripts/evaluate.py`, `scripts/regenerate_eval_quiz.py`, `scripts/eval_support.py`, `scripts/eval_support_v2.py`, `scripts/evaluate_quiz_grading.py`, `scripts/export_quiz_questions.py`, `scripts/experiments/parser_compare.py`, and this plan's status/evidence/handoff.
- Intentionally unchanged: the real `data/` directory, private `backend/.env`, `scripts/backup-study-data.py`, port 8765, `~/Applications`, golden evaluation sets, routes, schema, and prompts. No real model call, commit, or push.
- Verification: F1–F5 and commands/results are recorded in [evidence.md](evidence.md). Backend suite: 292 passed. Frontend typecheck and build passed. Uvicorn health smoke returned 200 and was stopped. Unset-`DATA_DIR` real-call probes exited 1; fake grading ran 45 synthetic cases with zero model cost. A deliberate backend guard probe failed as intended and was removed. `git diff --check` passed.
- Remaining limits: Playwright launched Chrome, but it aborted with `SIGABRT` before opening a page; browser flows are unverified. The requested app-use tests and server smoke invoked existing configuration loading, which reads `backend/.env` at runtime despite the plan's no-open constraint; its contents were not manually inspected, displayed, copied, or changed.
- Next action: Claude should independently review the diff and evidence, then rerun browser flows in a working browser environment if UI validation is required. The current user instruction prohibits commit and push.

## Claude's review (2026-10-12)

Accepted. Checked independently on `main`:
- importing `app.api` with a temporary `DATA_DIR` creates no file; the app object is a lazy wrapper;
- backend suite **292 passed**; the real `data/` directory (size and modification times of the database
  and its companions, and the file count) is identical before and after the import and the test run;
- browser suite with system Chrome, no retries: **12 passed, 1 skipped**; a plain run rewrites no
  screenshot under `plans/`.

Not run by Claude: the unset-`DATA_DIR` refusal of the live evaluation scripts (read the guard instead,
to avoid any chance of a live run on the wrong directory) and the server smoke start.
