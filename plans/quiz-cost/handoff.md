# Handoff: quiz-cost

Status: COMPLETE_WITH_CONCERNS · From: Claude · To: Codex · 2026-10-12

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

## Result

**COMPLETE_WITH_CONCERNS.** The quiz marks an eligible, unchanged chapter document with a 5-minute Anthropic cache breakpoint for each sequential generation call. The estimate presents a three-call typical forecast and the no-hit batch reservation bound in Vietnamese and English; deconstruct names its two figures the same way. [Claude's review](review-claude.md) found that a priced fake provider returned a positive typical estimate with a zero reservation bound. Both estimate functions now price fake-model calls at zero, matching their zero reservation and absence of external API spend, while the real-model calculations and accepted cache behavior remain unchanged. Citation mapping, question content rules, overlap retries, support checks and grading were left intact. [Evidence](evidence.md) records the tests, synthetic ledger pricing, 9,000-token arithmetic and changed assertions. The durable cache/estimate choice is in [decisions.md](../book-study-mvp/decisions.md); the user-facing behavior is in [README.md](../../README.md).

Final-code checks: **51/51** focused backend tests, **297/297** full backend tests, frontend typecheck and build passed. The new fake-provider quiz test failed before the repair and passes now; the existing deconstruct fake assertion was updated to require both amounts to be zero. Read-only review checked all fake/real model combinations offline and found the displayed bound at least as large as the typical amount. It also observed that the existing FakeProvider can record a nonzero synthetic ledger cost despite zero reservation; [evidence.md](evidence.md) distinguishes that from external spend. The quiz browser assertion was not weakened. Claude's prior browser run had **8 passed, 1 failed, 4 did not run**; Claude will rerun that suite after this fix. No real provider call was made here, so actual cache hits and spend remain unmeasured. Claude can measure those in the main checkout with `scripts/regenerate_eval_quiz.py` under its own spend guard, then review the result. No commit or push.
