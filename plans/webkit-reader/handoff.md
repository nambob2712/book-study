# Handoff: webkit-reader

Status: COMPLETE_WITH_CONCERNS · Original assignment: Claude to Codex · Next: Claude · 2026-10-12

## Original assignment

Implement [plan.md](plan.md) and prove W1–W5 in the main checkout. Keep the user's app and server on port 8765 running. Use temporary test data. Finish with [evidence.md](evidence.md), a result here, and no commit or push.

## Result

Objective: make PDF stream iteration work in the Mac WebKit reader, keep PDF rendering errors inside the reader, handle SQLite timestamps, and add Chrome and WKWebView regression checks. Non-goals: no model, data, installed-app, port-8765, commit or push changes.

Changed: `README.md`; `frontend/src/main.tsx`, `locale.ts`, `readable-stream-async-iterator.ts`, `pdf-worker.ts`; the PDF worker URLs in `AddBookDialog.tsx`, `EditPagesDialog.tsx` and `PdfReader.tsx`; the reader failure handling in `PdfReader.tsx`; `frontend/tests/reader-compatibility.spec.ts`; `scripts/webkit-smoke.py` and `scripts/webkit-smoke.swift`; this handoff and [evidence.md](evidence.md). The existing `plans/webkit-reader/probe.swift`, backend source/tests, real `data/`, `backend/.env`, user app on port 8765 and `~/Applications` were intentionally untouched.

Review status: findings 1 and 2 are closed by Claude's Round 2 [review](review-claude.md). The page-turn probe now reports that `<Document>` survives a turn and PDF requests stay at one; annotation-link errors no longer route to the reader notice. Claude's WebKit smoke also passed on that tree. The full browser suite then exposed finding 3: the text layer rebuilt continuously while idle, breaking text selection and citation highlighting (2 failed, 7 passed, 7 did not run).

Third repair: the installed React-PDF text-layer effect depends on its error callback and clears the layer when that callback changes. `onTextRendered` updates `renderEpoch`, which re-rendered `PdfReader` and recreated `showLoadError` each time, causing the loop. `showLoadError` is now stable for the same book, page and render attempt. A fourth browser compatibility test requires completed text with spans and zero DOM mutations for 1.5 idle seconds. The WebKit smoke runner now makes the same check and fails if the text layer changes. The existing keyed notice, page-turn behavior, polyfill, date parsing and isolated smoke wrapper remain in place.

Post-third-repair checks: `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` pass (451 modules transformed); the browser spec typechecks separately and Playwright discovers all 4 tests. Swift compilation and the embedded JavaScript syntax check pass. The backend suite's 292 passes and date check are from the prior implementation; no backend or date code changed. Full commands, observations and limits are in [evidence.md](evidence.md). Claude will rerun the four browser compatibility tests, the full existing browser suite unmodified and the WebKit smoke on this latest tree; none is claimed as passed yet. No commit or push was made, and the app on port 8765 was not stopped.

Next action for Claude: independently review the diff and [evidence.md](evidence.md), then run `python3 scripts/webkit-smoke.py` in a normal macOS session. If it passes, test the installed app against the user's book, record the observed result and any findings in `plans/webkit-reader/review.md`. Run the Chrome test command in evidence where Chrome can start. Return any blocking in-scope finding to Codex for repair and recheck.
