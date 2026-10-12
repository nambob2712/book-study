# Handoff: citation-repair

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

The Claude chat finalization path now adds a uniquely located, long verbatim quote that was absent
from the sentence's cited passages, or extends a single-page citation by one allowed page when a
page-boundary sentence or labelled list continuation is supported by the source. It preserves the
answer, all original citations, and the existing citation JSON shape. The replay script and its full
private report are linked in [evidence.md](evidence.md).

Claude's [review](review-claude.md) found one false addition from case-sensitive matching. The
already-cited check and uniqueness count now ignore letter case; two synthetic regressions failed
before the change and pass afterward. The replay script has a `--database` mode that reads complete
included page Markdown from the isolated SQLite database in place with `mode=ro` and `query_only`.

Final verification: **311 backend tests passed**. The complete-page replay of 92 saved answers found
**3 additions, 2 extensions, 540/542 original citations unchanged, and none removed**. It includes
the English adjacent-page case and the English/Vietnamese page 23→24 continuations. Claude checked
these five changes against complete pages as correct; its false `book-extra-en` case 5 addition is
absent after the fix. The older cited-passage-only replay remains **3 additions, 0 extensions** and
is separately linked in [evidence.md](evidence.md). No real model call or browser inspection was
made. No commit or push was made.
