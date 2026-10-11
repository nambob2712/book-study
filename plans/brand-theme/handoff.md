# Handoff: brand-theme

Status: COMPLETE_WITH_CONCERNS · From: Codex (implementation and local verification) · To: Claude (independent review) · 2026-10-10

## Objective and non-goals

- Objective: implement [plan.md](plan.md) B1–B7: the **Book Keeper** visible name, approved BK badge/mark across web and Mac, and the specified light/dark palette. See [evidence.md](evidence.md) for measured checks and rendered views.
- Non-goals and constraints remain plan §3: no model or evaluation work, no changes to private data/secrets, no new backend route or repo/bundle-identifier rename, no port 8765 process operation, no real Finder installation, and no commit or push. The logo/name/color decisions in plan §2 stayed fixed.

## Files changed

- Web UI: `frontend/src/App.tsx`, `styles.css`, `locale.ts`, `main.tsx`, `components/ModelMenu.tsx`, `frontend/index.html`, `frontend/package.json`, `frontend/package-lock.json`; the approved badge/mark SVGs now live once in `frontend/src/assets/brand/`. Added the copied Dancing Script OFL in `frontend/third-party-licenses/`.
- Mac and launcher: `macos/BookStudyAssistantApp.swift`, generated `macos/AppIcon.icns`, `scripts/generate-mac-icon.sh`, and the four launch/install scripts. The installer builds both app bundles in a staged directory before replacing installed bundles and guards bundle identifiers.
- Verification: `frontend/tests/brand-theme.spec.ts`, `frontend/playwright.config.ts` (brand test uses its own temporary server/DB at 8767), [screenshots/](screenshots/), and [reports/verification.md](reports/verification.md).
- Documentation and task state: `README.md`, `CLAUDE.md`, [decisions.md](../book-study-mvp/decisions.md) (brand-theme section only), [plan.md](plan.md), and [evidence.md](evidence.md). The design-only lockup and previews are in [reference/](reference/).
- Intentionally untouched: `data/`, `backend/.env`, backend application/tests, `prompts/`, `eval/`, `plans/book-study-mvp/` except the requested `decisions.md` section, `brand/.claude`, the internal bundle IDs/Swift filename/Python package/DB identifiers, port 8765, and `~/Applications`. No commit or push was made.

## Commands run and results

- Installed `@fontsource/dancing-script` with a writable npm cache at `/private/tmp/book-keeper-npm-cache`; the app imports only its Latin 700 stylesheet. `cmp -s` verified the copied OFL matches the installed package license. The production build emits local WOFF/WOFF2 and both SVGs under `/assets`; `rg -l 'googleapis|gstatic' frontend/web-out` returned no hits.
- Ran `scripts/generate-mac-icon.sh`; `file macos/AppIcon.icns` recognizes a Mac icon, and `iconutil -c iconset` extracted all ten PNG representations. [decisions.md](../book-study-mvp/decisions.md) records the rasterizer and packer choice. [Icon comparison](screenshots/icon-size-comparison.png) is static at 128 px beside TextEdit, not a live Dock capture.
- `zsh -n scripts/install-mac-apps.sh` passed. Three isolated `APPS_DIR` cases compiled both apps, linted both plists, verified icons/binary, removed only old bundles with the owned IDs, kept a foreign old-name bundle, and refused a foreign new-name bundle. A forced compiler-failure attempt was inconclusive because compilation finished within the imposed CPU limit; source review confirms staging precedes replacement.
- The old-name grep and all WCAG contrast values are in [evidence.md](evidence.md). Text pairs meet 4.5:1; focus/canvas meets 3:1; the final light border is 1.57:1 on white against the plan's old 1.52:1 value.

## Tests

- Backend: `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — **117 passed**, 56 deprecation warnings.
- Frontend: `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` — both exit 0; Vite reports a large-chunk warning.
- Browser: focused brand test **1 passed without retries** and produced the required light/dark × VI/EN screenshots plus mobile/chapter views. The isolated-project full E2E suite with one worker and no retries had **5 passed, 3 browser `newPage` failures before assertions, 1 opt-in capture skipped**. The same suite with one retry exited 0: **2 passed, 6 flaky, 1 skipped**; every active test eventually passed its assertions. See [verification.md](reports/verification.md) for exact commands and browser logs. A clean no-retry E2E pass was not observed in this macOS sandbox.
- A read-only source review identified two concrete issues, both resolved before this handoff: app-bundle staging and shared test DB interference. No remaining source defect was reported by that review.

## Open risks and acceptance gates

- **B6 concern:** Chromium/Chrome intermittently aborted before Playwright opened a page; logs include macOS service and display-link errors. A retry makes the suite exit 0, but a clean run remains to be observed in an unrestricted browser environment. Do not report B6 as cleanly green.
- The native app binary and icon were inspected in temporary bundles, but the real Finder apps and a live Dock launch were not exercised. The two old Finder apps remain in `~/Applications` until the user chooses to run `scripts/install-mac-apps.sh` after review.
- The shared Codex–Claude contract still requires an independent Claude review. No `review-claude.md` has been written in this implementation pass. `COMPLETE_WITH_CONCERNS` means the implementation is ready for that review, with the browser limitation stated above.

## Exact next action for Claude

Read [plan.md](plan.md), [evidence.md](evidence.md), this handoff, and the current changed source/test files. Independently check B1–B7, failure modes, security, and missing tests; write findings to `plans/brand-theme/review-claude.md` without editing the implementation. Classify findings as blocking, important, or informational. Codex then resolves accepted in-scope findings and reruns affected checks. Keep commit, push, and real Finder installation outside that review.
