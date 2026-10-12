# Reader-save rework evidence

Status: COMPLETE_WITH_CONCERNS · 2026-10-13 · `lane/n-reader-save` at `71768d0`

## Scope and design

Claude requested a simpler fix in [review-claude.md](review-claude.md). The only product-code change is in `frontend/src/hooks/useWorkspaceState.ts`:

- `pageChange` retains its one-at-a-time queue. A ref records the current page synchronously, so Enter followed by blur does not enqueue the same page twice.
- The existing `api.reader` already uses `fetch(..., { keepalive: true })`; its API and request body are unchanged.
- On `pagehide`, each active queue sends its still-pending page once with `api.reader` and clears that pending slot before dispatch. If the in-flight request resolves afterward, the queue cannot send the same pending page again. Active queues remain tracked across in-document book-route changes.
- Save failures while the document is open still use the existing notice. No new dependency was added.

`macos/`, touched `backend/` files, `frontend/src/App.tsx`, `frontend/src/api.ts`, and `frontend/src/types.ts` were restored to the lane baseline/main reader-save behavior. Migration 014 and `frontend/src/reader-save.ts` were removed. There is no reader intent in `localStorage`, no `window.bookKeeper*` global, and no README text about waiting to quit. The README quit sentence matches main; newer unrelated main documentation was not copied into this lane.

## Verification

| Check | Result |
| --- | --- |
| `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` | **292 passed**, 68 deprecation warnings; exit 0. Tests redirect `DATA_DIR` to temporary storage. |
| `npm --prefix frontend run typecheck` | Passed; exit 0. |
| `npm --prefix frontend run build` | Passed; exit 0. Vite reported its existing large-chunk warning. |
| `cd frontend && npx playwright test --list` | Passed after the final V1 adjustment; 19 tests in 8 files, including both reader-save tests. No browser ran. |
| Static review and `git diff --check` | Static code/race review found no further blocker within the accepted scope; final diff check passed. |

`frontend/tests/reader-save.spec.ts` keeps both browser tests. V1 still runs ten page 3 → page 2 → immediate-reload rounds with the page 3 response held after the server applies it. The baseline queue at `d031d5d` cannot dispatch pending page 2 before unload, so V1 is expected to fail there; **that baseline failure has not been run**. For the simpler design, V1 now waits for persisted backend page 2 and then reloads again to check the field, because the first reloaded document's GET may race ahead of the keepalive PATCH. V2 checks Enter followed by blur makes one PATCH using a page-side fetch counter after the first response is processed. Both tests were reviewed statically but **not executed** here, as the plan assigns browser checks to Claude.

No real `data/`, `backend/.env`, port 8765, or `~/Applications` was touched. No commit or push was made.

## Limits and next action

The ordinary queue dispatches page saves in order. The `pagehide` fallback can overlap the older in-flight request on a second connection; the server could theoretically process them out of order. Claude explicitly accepted that limit. This version does not wait for Mac app quit or persist retry intents after a failed keepalive request. A first reload may briefly show the old saved page if its GET wins the race; a later reload reflects the completed save.

Claude should independently inspect the uncommitted diff and this evidence, then run V1 and V2, `plans/webkit-reader/save-race-probe.mjs` for 10 rounds, `book-flow.spec.ts:34` 10 times, the full browser suite three times, and `python3 scripts/webkit-smoke.py`. Record exact pass/fail counts and return any blocking in-scope finding to Codex. These Chrome/WebKit gates are **not run** in this sandbox.
