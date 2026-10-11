# Frontend split evidence

2026-10-11 · Base commit `eb68674` · Status: **COMPLETE_WITH_CONCERNS**

The implementation is complete. The browser suite could not start Chrome in this sandbox, so its behavior assertions and a runtime network trace remain unverified here. No test, backend, locale, or style file was edited. No commit or push was made.

## F1 · Source split

| Source | Before | After |
|---|---:|---:|
| `frontend/src/App.tsx` | 673 | 218 |
| `frontend/src/components/StudyPanel.tsx` | 542 | 330 |
| `frontend/src/components/Library.tsx` | — | 73 |
| `frontend/src/components/Workspace.tsx` | — | 137 |
| `frontend/src/components/ChatView.tsx` | — | 225 |
| `frontend/src/hooks/useBookRoute.ts` | — | 22 |
| `frontend/src/hooks/useWorkspaceState.ts` | — | 174 |
| `frontend/src/hooks/useChatSession.ts` | — | 149 |
| `frontend/src/hooks/useAnnotations.ts` | — | 68 |

Among TypeScript sources, three files remain above about 300 lines: `StudyPanel.tsx` (330, five existing study tabs and citation controls after extracting chat), `PdfReader.tsx` (469, unchanged reader), and `locale.ts` (609, explicitly excluded from this task). Further splitting those existing views would increase the scope of this pure move.

The library is eager. The workspace, chat with its Markdown renderer, and the add, edit-pages, and settings dialogs load on demand. The PDF reader and `react-pdf` are reachable only through the workspace or PDF dialogs. Route parsing, per-book saved keys, API paths, text, selectors, and class names were retained. A synchronous Radix dialog fallback preserves the modal while a dialog chunk loads; an error boundary gives a retry action if a chunk fails. Dialog initialization waits one microtask so React StrictMode's first effect cleanup can cancel a duplicate initial request. Chat scroll restoration runs after the ChatView/Markdown chunk mounts, and the `/` shortcut retains a pending focus request until the input mounts.

## F2 · Build

- `npm --prefix frontend run typecheck`: exit 0 after final edits.
- `npm --prefix frontend run build`: exit 0 after final edits; 446 modules transformed. Vite warns that the lazy `TextLayer` chunk exceeds 500 kB. This warning is not a build failure.
- `git diff --check`: exit 0.
- `git diff eb68674 -- frontend/tests frontend/src/locale.ts frontend/src/styles.css backend`: empty.

The original `frontend/node_modules` symlink caused Vite to fail writing `.vite-temp` with `EPERM`. It was replaced with a real worktree-local directory using `npm ci` and a cache under `/private/tmp/book-keeper-frontend-split-npm-cache`; dependencies and the lockfile were not changed. The `.venv` symlink was used read-only.

## F3 · Emitted JavaScript

Sizes are exact bytes from `frontend/web-out/assets`; gzip is deterministic level 9 (`gzip.compress(..., compresslevel=9, mtime=0)`). The baseline was measured in this worktree before edits. Vite's displayed gzip figures use its own settings and differ slightly.

| Build | File | Bytes | gzip bytes |
|---|---|---:|---:|
| Before | `index-lQR8q_yX.js` | 1,243,402 | 373,166 |
| Before | `pdf.worker.min-Dswkl-cV.mjs` | 1,265,413 | 373,554 |
| After | `index-CjGkMAFP.js` | 294,498 | 91,736 |
| After | `locale-Bzr2aCiV.js` | 43,045 | 14,401 |
| After | `Workspace-DHWmHLh7.js` | 90,588 | 28,025 |
| After | `ChatView-DuwAStwm.js` | 166,272 | 49,590 |
| After | `AddBookDialog-Du1Ay7Xu.js` | 8,263 | 2,966 |
| After | `EditPagesDialog-NG_vBUFp.js` | 7,015 | 2,547 |
| After | `SettingsDialog-Cqo85-ba.js` | 9,776 | 3,000 |
| After | `TextLayer-DvE1M67-.js` | 630,199 | 187,608 |
| After | `pdf.worker.min-Dswkl-cV.mjs` | 1,265,413 | 373,554 |

The HTML and static import graph require `index` plus `locale` JavaScript for the library: **337,543 bytes / 106,137 gzip bytes**, down from **1,243,402 / 373,166**. That is **905,859 bytes (72.85%)** less raw JavaScript and **267,029 bytes (71.56%)** less gzip JavaScript. The PDF worker is a separate, deferred asset in both builds.

## F4 · Browser tests

The existing Playwright suite was attempted with `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models`. Its build/typecheck phase passed; Chrome exited with `SIGABRT` before page load in all eight active tests. Result: **0 passed, 8 failed at browser launch, 1 skipped**. The tests were not edited and these failures do not establish an application assertion failure. The suite was not rerun after the final source adjustments because browser launch remained the blocking condition. Claude must run the unchanged suite in an environment where Chrome starts. The baseline supplied in the handoff was 8 passed, 1 skipped on the main checkout.

## F5 · Local asset boundary

- Parsed the final `index.html`: all four `src`/`href` asset links begin with `/assets/`.
- Checked all 15 relative JavaScript chunk references in emitted application chunks (excluding an internal PDF worker import-map string): all resolve to existing files under `/assets/`. The worker itself is emitted under `/assets/`.
- Ran the temporary SQLite/FakeProvider test server on `127.0.0.1:8766` with no `.env` or real provider. Local HTTP probes returned 200 with matching asset sizes for `/`, `/books/smoke`, HTML assets, every emitted JavaScript chunk, and the PDF worker: **13/13** paths. The server was stopped afterward.
- Source `fetch` calls in `frontend/src/api.ts` use relative `/api/...` paths; the PDF worker URL is emitted by Vite under `/assets/`.

These checks show the emitted URLs and local server behavior. Because Chrome could not start, an end-to-end browser request log proving that no request leaves `127.0.0.1` is **not observed**. The final runtime F5 assertion remains for Claude's browser run.

## Review and handoff

Independent code review found and prompted fixes for lazy chat scroll restoration, chat state lifetime, slash-shortcut focus, duplicate StrictMode dialog requests, and chunk-load failure recovery. Its final pass found no remaining concrete code regression in the inspected flows. The review is source-based; it does not replace F4. See [handoff.md](handoff.md) for the remaining validation step.
