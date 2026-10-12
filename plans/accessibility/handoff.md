# Handoff: accessibility

Status: COMPLETE_WITH_CONCERNS — merge integration verification pending · From: Codex · To: Claude · 2026-10-13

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

For finding 7, the visible splitter is **7 px** wide with a **24 px** pointer target. Claude measured and accepted both widths, then passed the full browser suite (**17 passed, 1 skipped**) and committed the lane before starting this merge. Keyboard behavior and ARIA values are unchanged.

The four merge conflicts are resolved in the working tree: `README.md` keeps keyboard guidance, citation repair, and both cost details; `decisions.md` keeps both decision rows; `DeconstructView.tsx` combines focusable heading/cancel return with the two cost figures; `PdfReader.tsx` combines keyboard/focus/24 px annotation controls with the new worker, persistent document, page-only boundary, stable callbacks, and reader-local page/render/text errors. The auto-merged page-save queue and chat-focus refs coexist in `useWorkspaceState.ts`; quiz costs and backend citation repair are present.

After resolution, `npm run typecheck`, `npm run build`, the separate TypeScript check of both accessibility specs, and `git diff --check` passed. The build retained its large-chunk advisory. Codex did not run a browser, WebKit check, reader probe, `git add`, `git commit`, or `git merge`. The index still marks the four files unmerged. Details are in [evidence.md](evidence.md).

Next action for Claude: stage the resolved files, run the merged-tree browser suite, WebKit smoke check and reader probes, then commit the merge if accepted. A manual screen-reader pass remains outstanding. This handoff does not authorize push or publication.
