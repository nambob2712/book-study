# Evidence: WebKit reader

Status: REPAIRED_AWAITING_CLAUDE_RECHECK · 2026-10-12 · Implementer: Codex

The compatibility change is implemented. In [review-claude.md](review-claude.md), Claude closed findings 1 and 2 after browser and WebKit reruns, then found a continuous text-layer render loop in the full browser suite. The third repair and idle-stability checks are implemented. Frontend typecheck, build, browser-spec typecheck and Swift compilation pass; Claude's full browser and WebKit reruns on this latest tree are pending.

## Acceptance evidence

| Gate | Result |
|---|---|
| W1 | `frontend/src/readable-stream-async-iterator.ts` adds a feature-detected async iterator using `getReader()` and `releaseLock()` in `finally`. `frontend/src/main.tsx` loads it before app/PDF modules. `pdfjs-dist/build/pdf.worker.mjs` also has `for await (const chunk of readable)` in its `DecompressionStream` path (line 3861); page-level code alone cannot cover that realm. `frontend/src/pdf-worker.ts` loads the same polyfill before PDF.js, and all three React-PDF entry points use its Vite worker URL. The emitted worker bundle begins with the polyfill. This wrapper is smaller than switching React-PDF and PDF.js to a legacy build; no runtime dependency was added. |
| W2 | `frontend/tests/reader-compatibility.spec.ts` has four tests. The first two cover the missing and throwing stream iterator; Claude ran them before the review repairs: 2 passed. The third checks that turning a page preserves the document DOM element and does not request the PDF again; Claude's Round 2 page-turn probe measured `true`, `1 → 1` on the repaired tree. The fourth waits for completed fixture text, then requires non-empty spans, the same text layer and zero DOM mutation records under `.reader-document` for 1.5 seconds. The four-test spec typechecks and Playwright discovers all four tests; the new fourth test has not yet run in Chrome. |
| W3 | `scripts/webkit-smoke.py` still uses a free port other than 8765, temporary data and fake models. Claude ran it on the tree after findings 1 and 2 were repaired: exit 0, `WebKit smoke passed`; that older check only observed text momentarily and did not catch finding 3. `scripts/webkit-smoke.swift` now starts a `MutationObserver` after the completed text layer has `Cover` and spans, samples again after at least 1.5 seconds, and fails unless the same non-empty text layer remains with zero intervening DOM mutations. Post-change Swift compilation and embedded JavaScript syntax check pass; Claude's runtime rerun is pending. The original sandbox attempt timed out with macOS sandbox-extension and `WKErrorDomain Code=5` errors. |
| W4 | `formatDate` parses `YYYY-MM-DD HH:MM:SS[.fraction]` as UTC and returns unparseable input unchanged. With `TZ=America/Los_Angeles`, a Node script returned `11 thg 10, 2026` for both `2026-10-12T01:02:03Z` and `2026-10-12 01:02:03`, and returned `not-a-date` for garbage. |
| W5 | After the third repair, `npm --prefix frontend run typecheck`: pass. `npm --prefix frontend run build`: pass, 451 modules transformed (Vite reports its existing large-chunk warning). The browser spec's separate TypeScript check passes, Playwright lists all 4 tests, and `swiftc -module-cache-path /tmp/book-keeper-swift-module-cache -o /tmp/book-keeper-webkit-smoke-round2 scripts/webkit-smoke.swift` passes. Before this repair, `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests`: 292 passed, 68 existing deprecation warnings; no backend code changed. Claude's Round 2 full browser suite on the previous tree: 2 failed, 7 passed, 7 did not run. |

The browser spec was checked separately because `frontend/tsconfig.json` includes `src` and `vite.config.ts`, not `tests`:

```sh
cd frontend
node_modules/.bin/tsc --ignoreConfig --noEmit --target ES2022 --lib ES2022,DOM,DOM.Iterable --module ESNext --moduleResolution Bundler --skipLibCheck --strict --noUnusedLocals --noUnusedParameters --types vite/client tests/reader-compatibility.spec.ts
```

The date check used the real `formatDate` export:

```sh
TZ=America/Los_Angeles node --experimental-strip-types --input-type=module -e 'import {formatDate} from "./frontend/src/locale.ts"; const iso = formatDate("2026-10-12T01:02:03Z"); const sqlite = formatDate("2026-10-12 01:02:03"); const garbage = formatDate("not-a-date"); if (iso !== sqlite || garbage !== "not-a-date") throw new Error(JSON.stringify({iso,sqlite,garbage})); console.log(JSON.stringify({iso,sqlite,garbage}));'
```

## Reader failure containment

`PdfReader` uses React-PDF with `suspense={false}` and sends document, page, canvas and text failures to its existing in-pane notice and local Retry button. Annotation (link) layer errors leave the page readable. The notice remains keyed by book, page and render attempt so it does not remain on another page or book. The render boundary is inside `<Document>` and keyed by the same reader key, while `<Document>` is keyed only by book and render attempt. A normal page turn therefore remounts the page subtree without remounting the document. The workspace header and study panel are outside this failure region.

## Claude review repairs

Claude's isolated page-turn probe measured `documentElementSurvivedPageTurn: false` and PDF requests `1 → 2` before the first review repair; the baseline before the compatibility change measured `true` and `1 → 1`. The cause was a boundary around `<Document>` keyed by page. The boundary now wraps only the page subtree, and the page-turn test asserts both invariants. Claude also found that link-layer error callbacks had started replacing the whole page with a notice. Those two callbacks were removed; page load, canvas and text error callbacks remain. Claude closed both findings in Round 2: the WebKit smoke passed and the page-turn probe reported `true`, `1 → 1`.

## Text-layer render loop: cause and third repair

Claude's [churn probe](churn-probe.mjs) measured 135,210 DOM mutation records and zero spans after three idle seconds on the tree after the first two repairs; the pre-compatibility baseline measured zero mutations and two spans. The full browser suite then failed text selection and citation highlighting twice when run alone. The source-level cause is a callback dependency loop: `onRenderTextLayerSuccess={onTextRendered}` calls `setRenderEpoch`; `showLoadError` was recreated by every `PdfReader` render and passed as `onRenderTextLayerError`; in installed `react-pdf@11.0.0`, `Page/TextLayer.js` makes `onRenderError` depend on that callback (lines 160–169), its render effect depends on `onRenderError` (lines 185–244), and that effect clears `layer.innerHTML` before rebuilding it (line 193). A successful render therefore changed `renderEpoch`, changed the error callback identity, and restarted the text render without end. `showLoadError` now uses `useCallback` with the existing book/page/render-attempt key, so its identity remains stable when `renderEpoch` changes. The keyed error notice behavior remains the same. The new browser test and the stronger WebKit runner will verify the absence of idle churn when Claude runs them.

## Remaining checks

1. Claude runs the four Chrome compatibility tests after this repair: from `frontend/`, `node_modules/.bin/playwright test tests/reader-compatibility.spec.ts --project=study-flows --no-deps`. The new idle test must report non-empty spans and zero mutations.
2. Claude runs the full existing browser suite unmodified with `npm --prefix frontend run test:e2e`, including the two `book-flow.spec.ts` tests that failed before the third repair. Claude owns this check; no post-repair suite pass is claimed here.
3. Claude reruns `python3 scripts/webkit-smoke.py` after this repair and records its result. The wrapper does not install or restart the user's app. Its installed-app observation before the third repair showed the user's book open at page 28 with the study panel; no post-repair installed-app observation is claimed here.

No commit or push was made. The existing app process on port 8765 was not stopped or restarted; no real `data/`, `backend/.env`, model API or `~/Applications` was used.

Claude's independent review closed findings 1 and 2 and opened finding 3 after running the full browser suite. The third repair is ready for Claude's browser and WebKit checks; runtime closure and the full suite remain unverified on this latest tree.
