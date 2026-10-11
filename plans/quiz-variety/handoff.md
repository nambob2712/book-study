# Handoff: quiz-variety

Status: COMPLETE_WITH_CONCERNS · From: Claude · To: Codex · 2026-10-11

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

Implementation and local code verification are complete. See [evidence.md](evidence.md) for the acceptance table, changed test assertions, baseline overlap report, commands for the real comparison, and cost estimate.

- Files changed: `backend/app/quiz.py`, `backend/app/provider_anthropic.py`, `backend/tests/test_quiz.py`, new `backend/tests/test_quiz_overlap_report.py`, new `scripts/quiz_overlap_report.py`, `frontend/src/components/QuizView.tsx`, `frontend/src/locale.ts`, `README.md`, `plans/book-study-mvp/decisions.md`, this handoff and its evidence. The plan status was synchronized. No commit or push.
- Backend: `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` → **166 passed**, 56 deprecation warnings. Frontend: `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` passed; Vite gave a large-chunk warning. `git diff --check` passed.
- Baseline: `python3 scripts/quiz_overlap_report.py eval/quiz-grading-questions.jsonl` → 15 questions, 6 chapters, 13 pairs, 4 potential shared-passage pairs, 6 same-page pairs. The three pairs named in the plan appeared; one more pair appeared in chapter 18. The script's text comparison is a proxy because export rows lack raw citation offsets.
- Open risks: the browser suite stopped at Chrome/Chromium launch (`SIGABRT`; eight failures, one skipped), so no UI flow was observed. No real model call was made in this worktree. Claude's fresh six-chapter regeneration, export and manual semantic review in the main checkout remain outstanding under the plan's no-real-call boundary. Exact commands and expected cost range are in `evidence.md`.
