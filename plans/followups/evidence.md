# Evidence: followups

Status: COMPLETE_WITH_CONCERNS · 2026-10-12

The requested safety changes are implemented without a commit or push. Backend and build checks passed. The browser run reached Chrome launch, but Chrome exited with `SIGABRT` before a page opened, so UI flows remain unverified in this environment. Claude's separate review is still pending.

## Acceptance checks

| Check | Result | Evidence |
|---|---|---|
| F1 | Passed | `backend/tests/test_api_import.py` starts a fresh Python interpreter with temporary `DATA_DIR`. Importing `app.api` leaves the directory absent; first ASGI use returns `/api/health` 200 and then creates `app.db`. |
| F2 | Passed | With `backend/tests/conftest.py` already installed, `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` finished with **292 passed, 0 failed, 68 warnings** in 8.95s. A temporary probe test attempted to open the repository `data/app.db`; the guard raised `RuntimeError: Backend tests must not open the repository data directory` before the open. The probe test was removed. |
| F3 | Passed for unset `DATA_DIR` and fake grading | The real-call probes listed below all exited 1 and named `DATA_DIR=./data/real-verification`. `evaluate_quiz_grading.py` in fake mode ran 45 synthetic cases with zero model cost, using a temporary database and an explicit output under `/private/tmp`. No real model was called. |
| F4 | Passed | Uvicorn served `app.api:app` on `127.0.0.1:8766` with a fresh temporary `DATA_DIR`. `GET /api/health` returned HTTP 200 and `{"status":"ok"}`. The server process was stopped and its temporary directory removed. No listener remained on 8766 or 8767. |
| F5 | Passed for the requested attempt and plans-tree check; browser flows unverified | `npm --prefix frontend run build` passed. A plain `npm --prefix frontend run test:e2e` started the Playwright test servers and launched a Chrome process, which exited with `SIGABRT` before any page opened. Playwright reported 9 failures at browser launch and 4 tests not run. Immediately after the attempt, `git status --short plans/` had no output. The evidence and handoff files were written afterward. |

## Real-call refusal probes

Each command below was run with `DATA_DIR` removed from its environment. None reached a model call.

| Entry point | Probe | Result |
|---|---|---|
| `scripts/evaluate.py` | `--real-model claude-haiku-5-5` | Exit 1: `Real evaluation requires DATA_DIR=./data/real-verification` |
| `scripts/regenerate_eval_quiz.py` | default real generation | Exit 1: `Real quiz generation requires DATA_DIR=./data/real-verification` |
| `scripts/eval_support_v2.py` | `--result en` | Exit 1: `Real sentence judgment requires DATA_DIR=./data/real-verification` |
| `scripts/eval_support.py` | Awaited `judge_result_file(..., real=True)` with a nonexistent temp result path | Exit 1 before reading the result: `Real evaluation requires DATA_DIR=./data/real-verification` |
| `scripts/evaluate_quiz_grading.py` | `--real-model` | Exit 1: `Real grading requires DATA_DIR=./data/real-verification` |
| `scripts/export_quiz_questions.py` | default export | Exit 1: `Quiz question export requires DATA_DIR=./data/real-verification` |
| `scripts/experiments/parser_compare.py` | `measure retrieval --book think --parser app` | Exit 1 before creating output: `Parser retrieval comparison requires DATA_DIR=./data/real-verification` |

`scripts/backup-study-data.py` remains the stated exception and was not run. The existing frontend test server sets a temporary `DATA_DIR` before importing the app.

## Other checks and limits

- `npm --prefix frontend run typecheck` passed.
- `npm --prefix frontend run build` passed.
- `git diff --check` passed.
- The reviewer rechecked the fake/real grading split, relative `dir_fd` handling in the backend guard, parser retrieval guard, and screenshot paths; no blocking finding remained.
- The server smoke and app-use tests call the existing `Settings.from_env`, which reads `backend/.env` at runtime. Its contents were not manually inspected, displayed, copied, or changed. This runtime read is a limit against a literal no-open interpretation of the plan constraint. The real data files were not opened; the deliberate guard probe was intercepted before its open. Port 8765 was not bound.
- The browser scenarios need a rerun in an environment where Chrome can open a page. A successful build and attempted launch do not establish UI behavior.
