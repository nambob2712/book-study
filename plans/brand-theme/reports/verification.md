# Brand and theme verification (2026-10-10)

## Build and backend

- `npm --prefix frontend run typecheck` — exit 0, `tsc --noEmit`.
- `npm --prefix frontend run build` — exit 0, Vite transformed 437 modules. The output contains `book-keeper-mark-*.svg`, `book-keeper-badge-*.svg`, and local Dancing Script `.woff2`/`.woff` under `frontend/web-out/assets/`. Vite reports its existing large-chunk warning.
- `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — 117 passed, 56 warnings in 4.89s. Warnings are FastAPI/Starlette/SWIG deprecations.
- `rg -n -i 'googleapis|gstatic' frontend/web-out` — no matches.

## Browser checks

The test is [`frontend/tests/brand-theme.spec.ts`](../../../frontend/tests/brand-theme.spec.ts). It captures browser requests from before the first library navigation through all library and workspace loads, asserts every recorded hostname is `127.0.0.1`, verifies favicon HTTP 200 and SVG content type, and requires both the badge SVG and Dancing Script font to load from `/assets`. It checks the brand presentation, responsive overflow, and chapter highlight tokens.

The repo's Playwright config uses system Chrome, which aborts under this sandbox before a page opens. A temporary config at `/private/tmp/book-keeper-playwright-isolated.config.cjs` mirrored the repo's two projects and test servers (`8766` for study flows, `8767` for brand) and used Chromium headless shell v1248 with `--single-process --no-zygote --disable-gpu --disable-crash-reporter`. This config is a test-environment override outside the repo.

- `cd frontend && ./node_modules/.bin/playwright test --config=/private/tmp/book-keeper-playwright-isolated.config.cjs --project=brand-theme --workers=1 --reporter=line` — 1 passed in 4.5s, no retry.
- `cd frontend && ./node_modules/.bin/playwright test --config=/private/tmp/book-keeper-playwright-isolated.config.cjs --workers=1 --reporter=line` — 5 passed, 3 failed before assertions at `browserContext.newPage`, 1 skipped.
- `cd frontend && ./node_modules/.bin/playwright test --config=/private/tmp/book-keeper-playwright-isolated.config.cjs --workers=1 --retries=1 --reporter=dot` — exit 0: 2 passed, 6 flaky, 1 skipped in 41.8s. The six flaky cases failed during browser page creation on the first attempt, then passed their assertions on retry. Logs include macOS `scheduleApplicationNotification` failure, `hiservices-xpcservice` connection errors, and `CVDisplayLinkCreateWithCGDisplay failed`.
- Headless shell v1248 without `--single-process` aborts with MachPortRendezvousServer permission denied. Regular Chromium v1248 with the same sandbox args aborts with SIGABRT before opening a page. No stable no-retry full-suite run was observed.

Screenshots in [`plans/brand-theme/screenshots/`](../screenshots/) include the eight desktop library/workspace combinations (light/dark × VI/EN), two 375 px mobile states, two chapter states (light/dark EN at PDF page 2), and `icon-size-comparison.png`. The latter is a static comparison of 128 px Book Keeper and TextEdit icons, not a live Dock capture. Mobile and chapter screenshots were visually inspected; the mobile checks also assert no horizontal document overflow and visible header brand/title.

## Finder app installer

`zsh -n scripts/install-mac-apps.sh` passed. All installer invocations set `APPS_DIR` to a `mktemp -d` directory under `plans/brand-theme/`; the directory was removed afterward. `~/Applications` was not modified.

1. With both old-named bundles using the expected identifiers, `APPS_DIR=<temp>/success scripts/install-mac-apps.sh` created `Book Keeper.app` and `Stop Book Keeper.app`, then reported both old bundles removed. `plutil -lint` returned `OK` for both plists. Both plist `CFBundleIconFile` values are `AppIcon.icns`; each packaged icon matches `macos/AppIcon.icns`; the main executable exists and `file` reports `Mach-O 64-bit executable arm64`.
2. After adding an old-named `Book Study Assistant.app` with `com.other.example`, a second install reported `Kept ... Book Study Assistant.app (bundle identifier: com.other.example)` and left that bundle intact.
3. With a foreign `Book Keeper.app` in a separate temp directory, the installer refused replacement, reported `Cannot replace ... Book Keeper.app (bundle identifier: com.other.example)`, and left the bundle intact.
4. A CPU-limit attempt to force compiler failure was inconclusive: the compiler completed within one CPU second. Preservation on an actual Swift compile failure was not empirically verified.
