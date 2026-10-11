# Handoff: test-hardening

Status: COMPLETE_WITH_CONCERNS · From: Claude · To: Codex · 2026-10-11

Objective: implement [plan.md](plan.md) and prove T1–T4.

## Working conditions

- This directory is a git worktree on its own branch, created from commit `eb68674`. Other Codex sessions
  are working at the same time in the main checkout and in sibling worktrees. Stay inside this worktree.
  Read the main checkout only at the read-only paths named in this file. Never write there.
- There is no `backend/.env` here, so no real model call is possible. Do not create one.
- Ports 8766 and 8767 (browser tests) are shared by every session on this machine. Before a browser run,
  check that both are free; if not, wait and retry for up to ten minutes. Never stop a process you did
  not start.
- Do not commit or push. Claude reviews this worktree; any later commit or merge needs separate authorization.
- Do not put plan labels in code, comments, test names or file names. Follow `CLAUDE.md`.
- Final status in `handoff.md`: `COMPLETE`, `COMPLETE_WITH_CONCERNS` or `BLOCKED`, with a "Result" section
  (files changed, commands and measured results, open risks). Evidence goes in `evidence.md` next to it.

## Environment in this worktree

- Create a private environment here: `~/.local/bin/uv venv .venv` then install the project with its
  `test` extra plus the tools you need. Do not use or modify the main checkout's `.venv`.
- Baseline: 117 backend tests pass in about 5 seconds on the main checkout.
- The repository's own fixtures in `backend/tests/` show how to build a temporary database and books.

## Result

The implementation and acceptance checks T1–T4 are complete in this worktree. See [evidence.md](evidence.md) for the measured mutation scores, failing-first defect cases, migration replay, and full-suite result. This handoff remains `COMPLETE_WITH_CONCERNS` because the separate Claude Code review required by the shared cross-agent contract has not been recorded in `review.md`; residual mutation survivors also limit coverage claims.

### Files changed

- Production fixes: `backend/app/pdf_ingest.py` and `backend/app/citations.py`.
- Tests: `backend/tests/test_pdf_properties.py`, `backend/tests/test_citation_properties.py`, and `backend/tests/test_migration_replay.py`.
- Test dependency: `pyproject.toml` and `uv.lock` add Hypothesis to the `test` extra.
- Task records: `plans/test-hardening/plan.md`, this handoff, and `evidence.md`.

`backend/app/db.py`, `backend/app/api.py`, `providers.py`, `chat.py`, `quiz.py`, `scripts/`, `eval/`, the main checkout, and private `.env` files were intentionally untouched. The one-off mutation config and generated mutants were removed. Nothing was committed, pushed, merged, or deployed.

### Commands and measured results

- `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests`: **159 passed, 56 warnings, 7.13 seconds**; no failing tests remain. Focused regression tests failed before their fixes, then passed.
- One-off `mutmut 3.8.0` on the three modules: PDF **71.98% → 89.39%**, citations **79.60% → 99.65%**, DB **65.12% → 66.74%**. The score counts killed mutants over all generated mutants under the selected covered-line test run; details and residuals are in [evidence.md](evidence.md).
- Populated database migrations 1–9 → 10: **9/9** replay cases passed; 45 pre-step backups, row counts, and foreign keys checked.
- `uv lock --check --offline` with the private writable cache, `py_compile` for changed Python files, and `git diff --check`: passed. Browser tests and real-provider calls were not run because this backend-only task uses synthetic PDFs and no private `.env`.

### Open risks and next action

Mutation survivors remain mostly in optional PDF formatting/chunk split choices and DB CRUD outside migration replay; scores are not full behavior coverage. Existing dependency deprecation warnings remain. No blocker was found in T1–T4.

**Next action for Claude Code:** independently read [plan.md](plan.md), [evidence.md](evidence.md), the working-tree diff, and the new tests; record findings in `review.md` without editing the implementation. Codex should resolve any accepted in-scope findings and rerun affected checks. Do not commit, push, or merge under this handoff.
