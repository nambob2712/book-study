# Plan: Book Keeper brand and theme

Status: COMPLETE_WITH_CONCERNS · 2026-10-10 · Author: Claude (analysis and spec) · Implementer: Codex · [Evidence](evidence.md)

> Tóm tắt (VI): Đổi tên hiển thị của app thành **Book Keeper**, gắn logo BK vào giao diện, favicon và
> biểu tượng Dock, rồi đổi bảng màu giao diện theo tông của logo (xanh da trời, vàng sữa, trắng). Mọi
> cặp chữ/nền đã được tính độ tương phản và đạt WCAG AA.

## 1. Outcome

The app presents itself as **Book Keeper** everywhere a user can see: the web UI, the browser tab, the
macOS window, menus, alerts, and the two Finder apps. The BK logo appears in the library header, the
workspace header, the favicon, and the Dock icon. The light and dark themes use the logo's tones.

## 2. User decisions (do not reopen)

- Logo: the three SVGs in `brand/`, approved by the user on 2026-10-10.
- Name: rename **everywhere visible** to "Book Keeper". Internal identifiers stay (§5).
- Colors: white, milk-yellow and sky blue, exact values chosen by Claude (§4).

## 3. Constraints and non-goals

- Local only. The built app must make no request to any host other than `127.0.0.1`. No remote fonts
  or stylesheets.
- Text contrast stays at WCAG AA or better (§4). The PDF page background stays white.
- Restrained use of color: sky and cream are accents. No gradients on UI surfaces, no new decoration,
  no layout change beyond the header logo.
- Annotation colors (yellow/green/blue), citation highlight, shadows and the dialog overlay keep their
  current values. They are functional, not brand colors.
- Do not touch `data/`, `backend/.env`, the database, prompts, model code, or evaluation files.
- Do not write to `~/Applications`; verify the installer with `APPS_DIR` set to a temp directory inside
  the workspace. The user installs the real apps afterwards.
- Do not stop, restart or start anything on port 8765. Use the test server port for E2E.
- No commit or push.
- Non-goals: renaming the repo directory, bundle identifiers, Swift file, Python package, or DB;
  an anime mascot; a marketing page; new languages.

## 4. Theme tokens

Replace the values in `frontend/src/styles.css` `:root` and the dark media block, and add three tokens.

| Token | Light | Dark | Role |
|---|---|---|---|
| `--app-canvas` | `#FBFAF4` | `#0F1A22` | Page background (milk white / night blue) |
| `--app-surface` | `#FFFFFF` | `#16242E` | Cards, panels, dialogs |
| `--app-surface-alt` | `#EEF6FA` | `#1E313D` | Toolbars, hover |
| `--app-ink` | `#16303F` | `#EDF5F9` | Body text |
| `--app-muted` | `#4E6675` | `#A8BECA` | Secondary text |
| `--app-border` | `#BBD2DD` | `#36505E` | Borders |
| `--app-accent` | `#2F6F93` | `#8FD0EC` | Buttons, links, active tab (logo outline blue / sky) |
| `--app-accent-ink` | `#FFFFFF` | `#0D2733` | Text on accent |
| `--app-danger` | `#A13A32` | `#F2A69F` | Errors, destructive actions |
| `--app-focus` | `#1C86B8` | `#BDE6F7` | Focus ring |
| `--app-accent-soft` (new) | `#DDF0F8` | `#1D3B4B` | Selected or active item background, progress track |
| `--app-highlight` (new) | `#FFF4CF` | `#3A3420` | Current chapter, "you are here" hint |
| `--app-highlight-strong` (new) | `#F6D98B` | `#F6D98B` | Thin accents only (see below) |

Contrast computed by Claude (WCAG 2 relative luminance), light / dark:
- ink on canvas 13.1 / 16.0; ink on surface 13.7 / 14.4; ink on surface-alt 12.6 / 12.2
- muted on canvas 5.8 / 9.1; muted on surface 6.0 / 8.2; muted on surface-alt 5.5 / 7.0
- accent on surface 5.5 / 9.4; accent on canvas 5.3 / 10.4; accent on surface-alt 5.0 / 7.9
- accent-ink on accent 5.5 / 9.2; danger on surface 6.6 / 8.1
- ink on accent-soft 11.7 / 10.7; accent on accent-soft 4.7 / 7.0; ink on highlight 12.5 / 11.3;
  muted on highlight 5.5 / 6.4
- focus on canvas 3.9 / 13.3 (non-text, needs ≥3)

`--app-border` light was not computed for `#BBD2DD`. Compute it; it must be at least as visible as the
old border on white (old ratio 1.52). Darken slightly if it is not.

Where the new tokens may be used (and nowhere else):
- `--app-accent-soft`: `.book-progress` and `.workspace-progress` track; background of a *selected or
  active* item where the code today uses `--app-surface-alt` for that state (active tab trigger,
  checked menu item, pressed filter). Hover states stay on `--app-surface-alt`.
- `--app-highlight`: `.chapter-current` background and the "you are in chapter" hint.
- `--app-highlight-strong`: toast left border. The current chapter's left border uses `--app-accent` for visibility against the cream fill (upkeep decision, 2026-10-11).

Also:
- Add `--color-accent-soft` and `--color-highlight` to the Tailwind `@theme` block.
- `index.html`: two `theme-color` metas with `media` for light (`#FBFAF4`) and dark (`#0F1A22`).
- Update the inline loading-page colors in `macos/BookStudyAssistantApp.swift` to the new canvas and ink.

## 5. Name map

Change every user-visible string:
- Web: library heading, `document.title`/`index.html` title, the `locale.ts` brand key. The brand name is
  not translated.
- macOS app: window title, app menu items ("Giới thiệu …", "Ẩn …", submenu title), alert titles, the
  loading text.
- Finder apps: `Book Keeper.app` and `Stop Book Keeper.app`, with matching `CFBundleName`.
- Script messages in `start.sh`, `open-app.sh`, `stop-app.sh`, `install-mac-apps.sh`.
- `README.md` and `CLAUDE.md` headings and mentions. Add one line: "formerly Book Study Assistant".

Keep unchanged (internal):
- Bundle identifiers `com.local.bookstudyassistant.*`, the executable name, `BSARepoDir`, the window
  autosave name, the Swift file name, the repo directory, the Python package and its docstring, the
  FastAPI title, and everything under `plans/book-study-mvp/` (history).

Installer cleanup: after creating the new bundles, `install-mac-apps.sh` removes the two old-named
bundles from the same `apps_dir`, but only when the bundle's `CFBundleIdentifier` is exactly the one this
script wrote (`com.local.bookstudyassistant.open` / `.stop`). A same-named bundle with any other
identifier is left alone and reported.

## 6. Logo placement

Source files: `brand/book-keeper-badge.svg` (square icon), `brand/book-keeper-mark.svg` (round,
minimal), `brand/book-keeper-lockup.svg` (design reference only; it imports a remote font and must not
ship).

- Move the badge and mark SVGs to `frontend/src/assets/brand/` (one copy only). Move `brand/preview/*.png`
  and the lockup SVG to `plans/brand-theme/reference/`. Remove `brand/` only if it is then empty apart
  from `brand/.claude`; leave `brand/.claude` untouched.
- Import assets from `src/` so Vite emits them under `/assets` (the backend serves only `/assets`, `/`,
  `/books/{id}` and the PDF worker; do not add backend routes).
- Use `<img>` for the SVGs. Do not inline them (the badge has a gradient id).
- **Library header**: badge at 44 px beside the wordmark "Book Keeper". The wordmark is real text inside
  the page `h1`, in the accent color.
- **Workspace header**: badge at 24 px at the left of the title row, decorative (`alt=""`,
  `aria-hidden`). Do not add another link or button.
- **Favicon**: the mark SVG via `<link rel="icon" type="image/svg+xml">` processed by Vite.
- **Wordmark font**: self-host Dancing Script 700, Latin subset only, through the
  `@fontsource/dancing-script` package (OFL). Use it for the wordmark only:
  `font-family: "Dancing Script", "Snell Roundhand", cursive`. The rest of the UI keeps its system font.
- **Dock icon**: generate `macos/AppIcon.icns` from the badge (sizes 16–1024, with the usual macOS icon
  margin so it does not look larger than other Dock icons). Commit the `.icns` and a small script that
  regenerates it. The installer copies it to `Contents/Resources/AppIcon.icns` and sets
  `CFBundleIconFile` for both apps. Record the rasterizer you chose in `decisions.md`.

## 7. Acceptance criteria

Prove each in `plans/brand-theme/evidence.md` with a command, output or screenshot.

| # | Evidence |
|---|---|
| B1 | No user-visible "Book Study" or "Book Study Assistant" remains. Show the grep over the repo (excluding `node_modules`, `.venv`, `web-out`, `data`, `plans/book-study-mvp`) and explain each remaining hit against the "keep unchanged" list in §5 |
| B2 | Screenshots of the library and the workspace, in light and dark, in VI and EN: logo, wordmark and new colors visible. The favicon request returns 200 with an SVG content type |
| B3 | `styles.css` tokens equal §4. A computed contrast table for both themes covers every pair listed in §4 plus the final border value; all text pairs ≥4.5 and focus ≥3 |
| B4 | A Playwright check records every request made while loading the library and a workspace and asserts that all hosts are `127.0.0.1`. `web-out` contains no `googleapis` or `gstatic` string. The Dancing Script font file is served from `/assets` |
| B5 | With `APPS_DIR` set to a temp directory: the installer builds `Book Keeper.app` and `Stop Book Keeper.app`; both have `CFBundleIconFile` and `Contents/Resources/AppIcon.icns`; `plutil -lint` passes; the binary exists. Cleanup test: fake old-named bundles with the script's identifiers are removed, and one with a different identifier is kept and reported. `~/Applications` is not modified |
| B6 | Gates: backend tests pass; frontend build and typecheck pass; the E2E suite passes. State the counts as measured |
| B7 | `README.md`, `CLAUDE.md`, `decisions.md`, this task's `handoff.md` and `evidence.md` are updated. Final status is one of `COMPLETE`, `COMPLETE_WITH_CONCERNS`, `BLOCKED` |

## 8. Risks

- Dark-mode screenshots depend on emulating `prefers-color-scheme`; say which runs were emulated.
- The `.icns` margin is a visual judgment. Include a screenshot of the icon at 128 px next to a standard
  macOS app icon if one can be captured; otherwise say it was not compared.
- The old Finder apps stay installed until the user runs the installer. Say so in the handoff.
