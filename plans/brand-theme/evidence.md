# Brand-theme implementation evidence

Status: COMPLETE_WITH_CONCERNS · 2026-10-10 · Implementer: Codex

This record covers acceptance criteria B1–B7 in [plan.md](plan.md). Browser checks use the temporary test servers on `127.0.0.1:8766` and `127.0.0.1:8767`. The app on port 8765 and the real `~/Applications` directory were not changed.

## B1 — Visible name

The UI heading, tab title, localized brand key, native window/menu/alerts/loading page, Finder bundle names, and script messages say **Book Keeper**. Internal identifiers deliberately retain their old spelling as specified in plan §5.

```sh
rg -l -F 'Book Study' . -g '!**/node_modules/**' -g '!**/.venv/**' \
  -g '!**/web-out/**' -g '!data/**' -g '!plans/book-study-mvp/**' | sort
```

At final verification, the command returned:

```text
./CLAUDE.md
./README.md
./backend/app/__init__.py
./backend/app/api.py
./plans/brand-theme/codex-run.log
./plans/brand-theme/evidence.md
./plans/brand-theme/plan.md
./plans/brand-theme/reports/verification.md
./scripts/install-mac-apps.sh
```

`README.md` and `CLAUDE.md` contain the requested “formerly Book Study Assistant” historical note. The backend hits are the internal package docstring and FastAPI title, intentionally unchanged. The installer mentions old bundle paths only to retire owned installations safely. The plan, this evidence, the verification report, and captured session log are task history. No application-facing old-name string remains in the searched source.

## B2 — Logo, title, favicon, rendered views

The library uses the 44 px badge beside real `<h1>` wordmark text; the workspace uses a decorative 24 px badge. The favicon is the separate mark SVG. Vite emits both SVGs as local `/assets` files; the library badge import uses `?no-inline` to prevent small-file data URL inlining. The brand wordmark alone uses local Dancing Script 700 Latin.

The Playwright brand test asserts the heading, image dimensions and successful loading, `/assets/*.svg` paths, page title, computed wordmark font, and favicon HTTP `200` with `image/svg+xml`. Its screenshots use a synthetic four-page PDF and the test server's FakeProvider; they demonstrate UI rendering, not model quality. The eight desktop captures show the same library and workspace content in both languages and color schemes:

| View | Light VI | Dark VI | Light EN | Dark EN |
|---|---|---|---|---|
| Library | [image](screenshots/library-light-vi.png) | [image](screenshots/library-dark-vi.png) | [image](screenshots/library-light-en.png) | [image](screenshots/library-dark-en.png) |
| Workspace | [image](screenshots/workspace-light-vi.png) | [image](screenshots/workspace-dark-vi.png) | [image](screenshots/workspace-light-en.png) | [image](screenshots/workspace-dark-en.png) |

Additional checks: [375 px library](screenshots/library-light-vi-mobile.png), [375 px workspace](screenshots/workspace-dark-en-mobile.png), [current chapter light](screenshots/chapters-light-en.png), [current chapter dark](screenshots/chapters-dark-en.png). I inspected the rendered screenshots: logo and hierarchy are legible, the PDF page remains white, the active chapter has a cream background and left border, and the mobile header fits without page-level horizontal overflow. Dark mode is **Playwright emulation** of `prefers-color-scheme: dark`, not an operating-system theme change.

The Dock asset is `macos/AppIcon.icns`, generated from the approved badge. [This 128 px comparison](screenshots/icon-size-comparison.png) renders it beside the standard TextEdit icon at the same size; its visible bounds are similar. It is an icon-asset comparison, not a launched Dock screenshot. `file macos/AppIcon.icns` reports a Mac OS X icon, and `iconutil -c iconset` successfully extracts ten PNG representations. The rasterizer/packer choice is recorded in [decisions.md](../book-study-mvp/decisions.md).

## B3 — Theme values and contrast

The two `:root` blocks in `frontend/src/styles.css` match every hex value in plan §4. `@theme` exposes `accent-soft` and `highlight`; the two `theme-color` metas and native loading page use the new canvas values. New soft/highlight uses are confined to the plan's selected/active, progress, chapter, hint, and toast states. Existing PDF white, annotation colors, citation highlight, overlay, and shadows remain functional colors.

Computed from the final CSS hex values using WCAG 2 relative luminance `(Llighter + 0.05) / (Ldarker + 0.05)`:

| Foreground / background | Light | Dark |
|---|---:|---:|
| ink / canvas | 13.14 | 15.98 |
| ink / surface | 13.74 | 14.35 |
| ink / surface-alt | 12.56 | 12.18 |
| muted / canvas | 5.77 | 9.14 |
| muted / surface | 6.03 | 8.21 |
| muted / surface-alt | 5.51 | 6.97 |
| accent / surface | 5.50 | 9.35 |
| accent / canvas | 5.26 | 10.41 |
| accent / surface-alt | 5.03 | 7.94 |
| accent-ink / accent | 5.50 | 9.15 |
| danger / surface | 6.63 | 8.09 |
| ink / accent-soft | 11.71 | 10.69 |
| accent / accent-soft | 4.69 | 6.97 |
| ink / highlight | 12.49 | 11.25 |
| muted / highlight | 5.48 | 6.43 |
| focus / canvas (non-text) | 3.90 | 13.29 |
| border / surface (non-text) | 1.57 | 1.86 |

All listed text pairs are at least 4.5:1; focus/canvas is at least 3:1. The light border is 1.57:1 on white, above the former 1.52:1 recorded in plan §4. Border contrast is recorded for comparison, not claimed to be an AA text pair.

Reproduction command, run from the repo root:

```sh
node - <<'JS'
const fs = require('fs');
const css = fs.readFileSync('frontend/src/styles.css', 'utf8');
const themes = [...css.matchAll(/:root\s*\{([^}]*)\}/g)].map(m =>
  Object.fromEntries([...m[1].matchAll(/--app-([\w-]+):\s*(#[0-9a-fA-F]{6});/g)].map(x => [x[1], x[2]])));
const pairs = [['ink','canvas'],['ink','surface'],['ink','surface-alt'],['muted','canvas'],
  ['muted','surface'],['muted','surface-alt'],['accent','surface'],['accent','canvas'],
  ['accent','surface-alt'],['accent-ink','accent'],['danger','surface'],
  ['ink','accent-soft'],['accent','accent-soft'],['ink','highlight'],
  ['muted','highlight'],['focus','canvas'],['border','surface']];
const luminance = hex => {
  const channels = [1,3,5].map(i => parseInt(hex.slice(i,i+2),16)/255)
    .map(v => v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4);
  return .2126*channels[0]+.7152*channels[1]+.0722*channels[2];
};
const ratio = (a,b) => {
  const [hi,lo] = [luminance(a),luminance(b)].sort((x,y) => y-x);
  return ((hi+.05)/(lo+.05)).toFixed(2);
};
for (const [fg,bg] of pairs)
  console.log(`${fg}/${bg}\t${ratio(themes[0][fg],themes[0][bg])}\t${ratio(themes[1][fg],themes[1][bg])}`);
JS
```

## B4 — Local-only browser assets

`frontend/tests/brand-theme.spec.ts` listens to every page `request` across library/workspace loads and asserts every recorded URL has hostname `127.0.0.1`. It additionally asserts the Dancing Script font request is from `/assets`, that the badge is served from `/assets`, and that the favicon responds as SVG. `frontend/playwright.config.ts` gives this test an isolated temporary database on port 8767, avoiding races with the study-flow suite on 8766.

```sh
rg -l 'googleapis|gstatic' frontend/web-out
# no output
rg --files frontend/web-out/assets | rg '(book-keeper|dancing-script)' | sort
```

The second command returned the emitted badge and mark SVGs plus Latin 700 WOFF and WOFF2 files. The installed package is `@fontsource/dancing-script`; its OFL text is copied to `frontend/third-party-licenses/dancing-script-OFL.txt` (`cmp -s` with the package `LICENSE` exited 0). The built page has no remote stylesheet or font import.

## B5 — Finder installer

`zsh -n scripts/install-mac-apps.sh` passed after the final staging change. A zsh harness set `APPS_DIR` to a disposable directory in the workspace, created fake old-named bundles with `Info.plist` identifiers, and invoked `scripts/install-mac-apps.sh` three times. The real `~/Applications` path was not passed to the installer.

| Check | Observed result |
|---|---|
| First install with two owned old bundles | Created `Book Keeper.app` and `Stop Book Keeper.app`; removed both old bundles whose IDs matched `com.local.bookstudyassistant.open` and `.stop`. |
| New bundles | `plutil -lint` reported `OK` for both; both plists contain `CFBundleIconFile=AppIcon.icns`; both have `Contents/Resources/AppIcon.icns`; main binary is `Mach-O 64-bit executable arm64`. |
| Old same-name bundle with foreign ID | Output reported `Kept ... Book Study Assistant.app (bundle identifier: com.other.example)`; it remained present. |
| New same-name bundle with foreign ID | Installer refused with `Cannot replace ... Book Keeper.app (bundle identifier: com.other.example)` and preserved it. |

The installer constructs and validates both new bundles under `APPS_DIR/.book-keeper-install.*` before replacing any installed new-name bundle. A simulated compiler failure was attempted with a CPU limit, but the compiler finished inside that limit, so that failure path was **not empirically exercised**. The ordering is source-reviewed; the negative foreign-identifier guard was executed.

## B6 — Test gates

| Gate | Measured result |
|---|---|
| `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` | **117 passed**, 56 deprecation warnings (FastAPI/Starlette/SWIG). No model API calls. |
| `npm --prefix frontend run typecheck` | Exit 0. |
| `npm --prefix frontend run build` | Exit 0, 437 modules transformed; emitted Book Keeper HTML, SVGs and local font assets. Vite reported a large-chunk warning. |
| `npx playwright test --list` from `frontend/` | 9 collected: 7 study-flow tests, 1 brand test, 1 opt-in thesis capture test. |
| Focused brand project, matching Chromium headless shell | **1 passed without retries**; generated the screenshots and exercised B2/B4 assertions. |
| Full isolated-project E2E, one worker, no retries | **5 passed, 3 browser-start failures, 1 skipped**. The failures occurred at `browserContext.newPage` before app assertions. |
| Full isolated-project E2E, one worker, one retry | Exit 0: **2 passed, 6 flaky, 1 skipped**. Every active test passed its assertions in at least one attempt; six first attempts lost the browser before a page opened. The skip is the existing opt-in `capture-v7.spec.ts`. |

The full-suite command was:

```sh
cd frontend
./node_modules/.bin/playwright test \
  --config=/private/tmp/book-keeper-playwright-isolated.config.cjs \
  --workers=1 --retries=1 --reporter=dot
```

The temporary config mirrored the repository's two project/server setup and selected the downloaded Playwright 1.64.0 matching Chromium headless shell (`v1248`) with `--single-process --no-zygote --disable-gpu --disable-crash-reporter`. This override is a sandbox test workaround, not a repo runtime dependency. The normal `channel: "chrome"` path exited `SIGABRT` here. Without `--single-process`, the shell failed with `MachPortRendezvousServer` permission denied; regular Chromium v1248 also exited `SIGABRT` before opening a page. Failed attempts logged macOS `scheduleApplicationNotification`, `hiservices-xpcservice` connection, and `CVDisplayLinkCreateWithCGDisplay` errors. The code review found and fixed a separate real test race by giving the brand test port 8767 and its own temporary DB. After that isolation, there were **no app assertion failures**, but a clean no-retry E2E pass remains unobserved on this machine. B6 is therefore **passed with retries, with a browser-environment concern**, not recorded as a clean green gate.

The exact command log and installer cases are in [verification.md](reports/verification.md). Both temporary test ports were free after the runs.

## B7 — Documentation, review, status

`README.md` explains the new Finder app names, icon regeneration, and local font license. `CLAUDE.md` names the app while keeping internal contract notes. [decisions.md](../book-study-mvp/decisions.md) records the icon generation choice. This file and [handoff.md](handoff.md) are the task-specific record. Source review found and resolved two concrete issues before handoff: installation now builds both bundles before replacing installed ones, and the brand test has its own server/database. An independent Claude review requested by the handoff remains the next cross-agent step; it will write `plans/brand-theme/review-claude.md` separately. The task status is `COMPLETE_WITH_CONCERNS` because of the browser-start flakiness and pending independent review.

No commit or push was made. The two old Finder apps in real `~/Applications` remain until the user runs `scripts/install-mac-apps.sh`; the test installer used only a workspace temporary `APPS_DIR`. The native app was compiled through the installer check, but the real Finder installation and Dock launch were not exercised.
