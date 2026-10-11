# Handoff: integration

Status: NOT_STARTED · From: Claude · To: Codex · 2026-10-11

Objective: carry out [plan.md](plan.md) and prove I1–I7.

## Working conditions

- This is a git worktree on branch `integration`. Its git metadata lives in the main checkout's `.git`
  directory, which this session may write so that merges and commits work. Use that access for git
  operations on `integration` only.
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
