# Handoff: selector-fallback

Status: COMPLETE_WITH_CONCERNS · From: Claude · To: Codex · 2026-10-11

Objective: implement [plan.md](plan.md) and prove S1–S4.

- This is a git worktree on its own branch, created from `main` at `2e72f6e`. Other sessions work in
  sibling worktrees and the main checkout. Stay inside this worktree.
- Create a private Python environment here (`~/.local/bin/uv venv .venv`, then install the project with
  its `test` extra). Do not use the main checkout's environment.
- Finish with `plans/selector-fallback/evidence.md` and a "Result" section here. Final status:
  `COMPLETE`, `COMPLETE_WITH_CONCERNS` or `BLOCKED`.

## Result

The selector now uses one to five valid chapters in returned order, and selector failure uses the whole included book for answer generation only when its counted prompt is at or below the configurable 150,000-token fallback limit. A larger prompt or failed count uses retrieved pages. The decision and user-facing behavior are recorded in [decisions.md](../book-study-mvp/decisions.md) and [README.md](../../README.md).

[Evidence and S1–S4 mapping](evidence.md): the offline focused run passed 16 tests (15 deselected), and the clean PTY backend suite passed 168 tests (56 warnings). Syntax compilation and `git diff --check` passed. No real model call, commit, or push occurred.

Concern: the complete included book is still sent to Anthropic `messages.count_tokens` before the new answer-generation guard applies. Earlier non-PTY test runs stalled during a FastEmbed download, but a later live check found none of their three processes. The clean PTY suite passed. See [evidence.md](evidence.md) for the changed old-test expectation, fixture correction, and process detail.
