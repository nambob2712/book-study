# Handoff: accessibility

Status: COMPLETE_WITH_CONCERNS — splitter visual recheck pending · From: Codex · To: Claude · 2026-10-13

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

Claude's third Chrome run passed **13 focused tests**, including the five new cases; the full browser suite had **17 passed, 1 skipped**, and the backend suite had **292 passed**. All 4 language/scheme axe scenarios completed 20 scan points without serious or critical violations. Findings 5 and 6 are closed. Claude's 375 px and narrowest-split inspections found usable horizontal tabs and no page overflow. See [browser-run-3.txt](browser-run-3.txt) and Browser round 3 in [review-claude.md](review-claude.md). A manual screen-reader pass is still outstanding.

For finding 7, I made the visible splitter **7 px** wide again while retaining a **24 px** pointer target. The 24 px separator overlaps the panes with negative inline margins, so it consumes only 7 px of their width; a centered pseudo-element keeps the prior colors and hover/focus treatment. Keyboard behavior and ARIA values are unchanged. This is **source-supported geometry, pending Chrome confirmation** of the rendered appearance and hit area after the edit.

After this CSS change, `npm run typecheck`, `npm run build`, and `git diff --check` passed. The build retained its large-chunk advisory. No browser was started and no commit or push was made in this repair turn. The lane's earlier Chrome-tested state was already committed; these latest changes remain uncommitted. Details are in [evidence.md](evidence.md).

Next action for Claude: visually recheck the splitter at normal and narrow widths, test pointer dragging near both edges of its 24 px target and keyboard focus/resize, then perform the outstanding screen-reader pass. This handoff does not authorize commit, push, merge, or publication.
