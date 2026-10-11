# Handoff: integration

Status: BLOCKED · From: Codex · To: Claude · 2026-10-11

Objective: carry out [plan.md](plan.md) and prove I1–I7.

## Working conditions

- This is a git worktree on branch `integration`. Its git metadata lives in the main checkout's `.git`
  directory. The intended write access to its existing `.git/worktrees/integration` directory was
  denied in this session; see Result below. Use that access for git operations on `integration` only
  once the runner's grant is repaired.
- Other sessions may be working in the main checkout and in sibling worktrees. Do not read or change
  them, except that every `lane/*` branch is readable through git.
- Ports 8766 and 8767 are shared by every session on this machine: check they are free before a browser
  run, wait up to ten minutes if not, and never stop a process you did not start.
- For browser tests set `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`.

## What Claude measured on the branches

- Frontend split: unchanged browser suite passes except the racy test described in the plan.
- Active recall (`b2`): its own browser test passes in Vietnamese and English; existing tests pass
  except the same racy test.
- Deconstruct (`c2`): full browser suite 9 passed, 1 skipped.
- Test hardening: 159 backend tests pass on its branch.

## Finish

Write `plans/integration/evidence.md`, set the status line here to `COMPLETE`,
`COMPLETE_WITH_CONCERNS` or `BLOCKED`, and add a "Result" section: commits made, commands and measured
results, open risks, anything Claude must check in a real browser.

## Result

The first merge (`lane/f-parser-compare`) exited before changing files because this session cannot
create `.git/worktrees/integration/ORIG_HEAD.lock` (`Operation not permitted`). Normal staging and
commits hit the same denied metadata directory. No merge or commit was made, and nothing was pushed.
The `integration` ref remains `42fbd36`. `main` was already `aab51c9` at the start of this run;
this run did not change it or any lane ref. See [evidence.md](evidence.md) for the attempted command,
per-lane status, checks and the safe continuation.

One independent repair remains uncommitted: `frontend/tests/book-flow.spec.ts` waits for a loaded
library row or empty-state heading before counting books in the legacy-language test. `npm ci`, a
private `uv` environment, typecheck, pre-merge build, Playwright test discovery and `git diff --check`
passed. The targeted browser run is recorded in the evidence file; Chrome exited before any UI
assertion. The backend suite, integrated build/chunk sizes, migration replay and browser suite/spec
order cannot be marked complete until the normal merges are possible. The new feature specs use the
shared browser-test server and need order/isolation verification against the first book-flow test.
Claude's real-browser review remains
outstanding after integration.

Before resuming, give the runner write access to the existing `.git/worktrees/integration` directory,
inspect the worktree state, and continue the five normal merges in plan order. Preserve the current
uncommitted test repair and docs for a focused follow-up commit. The newer `main` commits also need
reconciliation before any later fast-forward; do not reset or modify `main` here.
