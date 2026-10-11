# Handoff: active-recall

Status: BLOCKED at browser verification · From: Claude · To: Codex · 2026-10-11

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

## Result

**Final status: BLOCKED.** Implementation is present and backend/typecheck/build gates pass, but
required browser assertions and six light/dark screenshots could not run in this environment.
[Evidence and exact commands](evidence.md) distinguish verified results from unobserved UI behavior.

**Files changed:** `backend/migrations/011_retrieval_practice.sql`;
`backend/app/db.py`, `quiz.py`, `recall.py`, `practice.py`, `provider_core.py`, `api.py`,
`api_models.py`, `api_settings_quiz.py`; `prompts/chapter-free-recall-v1.txt`;
`frontend/src/App.tsx`, `api.ts`, `locale.ts`, `styles.css`, `types.ts`;
`frontend/src/components/QuizView.tsx`, `StudyPanel.tsx`, `RecallView.tsx`, `PracticeView.tsx`;
`backend/tests/test_quiz.py`, `test_retrieval_practice.py`;
`frontend/tests/test_server.py`, `retrieval-practice.spec.ts`;
`CLAUDE.md`, `README.md`, `plans/book-study-mvp/plan.md`, `decisions.md`, and the active-recall
plan/evidence/handoff.
No commit or push was made.

**Measured gates:** full backend suite 150 passed with 56 dependency/deprecation warnings; focused
retrieval/quiz suite 38 passed; frontend typecheck and production build passed; `git diff --check`
passed. Playwright discovered one new test but Chrome exited SIGABRT before opening a page. A
separate bundled Chromium launch hit macOS Mach port permission denial. In-app browser was
unavailable, and automatic Computer Use approval rejected Chrome and Safari. The test server on
port 8878 was stopped. No manual browser flow or screenshots are claimed.

**Open risks and next gate:** run the fake-provider Playwright flow on a machine where the browser
can launch, inspect the six generated screenshots, and record the observed result. Real Haiku
quality/cost remains unmeasured here because this worktree has no API key. No production server was
restarted. With another run, check browser launch permission before spending time on UI automation;
keep the same feature and acceptance contract.
