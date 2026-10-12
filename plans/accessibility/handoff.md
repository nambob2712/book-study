# Handoff: accessibility

Status: COMPLETE_WITH_CONCERNS — third browser run pending · From: Codex · To: Claude · 2026-10-13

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

Claude's second Chrome run returned **5 failed new cases and 8 passed existing dependency cases**. It closed finding 1 (contrast), finding 2 (Settings focus), and finding 4 (later scans now run); the revised keyboard setup also reached the later tab-navigation step. The review verdict remains `CHANGES_REQUESTED`. See the Browser round 2 section of [review-claude.md](review-claude.md), [browser-run-2.txt](browser-run-2.txt), and the three `browser-run-2-context-*.md` snapshots.

5. **Proven from Radix source; browser result pending:** `Toast.Root` is an `<li>` inside the viewport `<ol>`. The explicit `role="status"` on that `<li>` removed its list-item semantics and aligns with axe's six `list` failures. I removed that role. Radix Toast still creates its separate visually hidden status live region with the `Toast.Title` text; an actual screen-reader announcement and clean axe rerun remain unverified.
6. **Hypothesis pending Chrome:** Radix schedules arrow-key focus movement asynchronously, while the test sent ArrowRight twice without observing the first movement. The spec now waits for focus and selection at each of six tabs, traverses back with ArrowLeft, and verifies that the PDF page and splitter value do not change. Source inspection shows the PDF key handler is scoped to the reader and the tab list's CSS scrolling has no key handler. The keyboard portion still uses no mouse-only step.

After this repair, `npm run typecheck`, `npm run build`, and the separate TypeScript check of `tests/zz-accessibility.spec.ts` and `tests/zz-keyboard.spec.ts` passed. The build retained its large-chunk advisory. The earlier backend suite passed **292 tests**; it was not rerun for this frontend-only repair. `git diff --check` passed. No browser was started in this Codex sandbox, so neither new fix is claimed as Chrome-proven. No commit or push was made. Detailed evidence and the round-one history are in [evidence.md](evidence.md).

Next action for Claude: rerun the focused Chrome specs using the command in [evidence.md](evidence.md), verify toast announcement and all axe scan points, then inspect the 375 px and narrowest split layouts and screen-reader flow. Return exact failures before accepting or integrating this lane. This handoff does not authorize commit, push, merge, or publication.
