# Handoff: reader-save

Initial handoff: NOT_STARTED · From: Claude · To: Codex · 2026-10-12

Objective: implement [plan.md](plan.md) and prove V1, V2 and V5; prepare V3 and V4 for Claude.

- This is a fresh worktree of `main` at `d031d5d`. Set up `.venv` and `frontend/node_modules` here if
  you need them for typecheck and build.
- Finish with `plans/reader-save/evidence.md` and a "Result" section here. Final status: `COMPLETE`,
  `COMPLETE_WITH_CONCERNS` or `BLOCKED`.

## Result

Status: COMPLETE_WITH_CONCERNS · From: Codex · To: Claude · 2026-10-13

Objective: implement the frontend-only [required design](review-claude.md) after Claude withdrew the stronger ordering and Mac quit requirements. Keep the serial page-save queue, suppress the Enter/blur duplicate, send a still-pending page once on `pagehide` with the existing `keepalive` request, and preserve save errors while open. Non-goals: schema/API or Mac wrapper changes, durable browser retry storage, changing chat/study behavior, publication, or claiming browser/WebKit acceptance from a build.

Changed: `frontend/src/hooks/useWorkspaceState.ts`; both cases in `frontend/tests/reader-save.spec.ts` were kept, with V1's first-reload field assertion changed to backend persistence followed by a second reload because the first GET may precede the keepalive PATCH. [plan.md](plan.md), this handoff, and [evidence.md](evidence.md) now describe the narrowed guarantee.

Restored or removed: touched `backend/` and `macos/` files, `frontend/src/App.tsx`, `frontend/src/api.ts`, and `frontend/src/types.ts` have no local reader-save diff; migration 014 and `frontend/src/reader-save.ts` were removed. The README quit sentence is back to main's wording, with no local README diff. No reader-intent `localStorage` or `window.bookKeeper*` globals remain. Claude's [review-claude.md](review-claude.md) was left untouched.

Intentionally untouched: real `data/`, `backend/.env`, port 8765, `~/Applications`, existing browser tests, frozen evaluations, secrets, and Git history. No commit or push.

Passed: `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` (**292 passed**, 68 warnings); `npm --prefix frontend run typecheck`; `npm --prefix frontend run build`; Playwright discovery (19 tests); and `git diff --check`. Exact results are in [evidence.md](evidence.md). No failing gate remains among commands run.

Not run: V1/V2 in a browser, baseline V1 failure confirmation, V3 race probe/book-flow/full-suite repetitions, or V4 WebKit smoke. This sandbox cannot start a browser; these remain Claude's acceptance gates. Open limit: the pagehide fallback can overlap an in-flight request on another connection, so server processing order is not absolute; Claude accepted that in the review. A first reload can briefly read the old page before persistence completes. Mac app quit is not delayed.

Next action for Claude: read the current diff, [review-claude.md](review-claude.md), the two tests and [evidence.md](evidence.md); run V1/V2 and the exact V3/V4 Chrome/WebKit checks listed in evidence, then record measured counts. Return any blocking in-scope finding to Codex before integration. Commit and push remain outside this handoff.
