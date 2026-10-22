# Reader scorecard: how the eight areas are scored, where they stand, where they must reach

Status: baseline measured 2026-10-21 (before phases 1–2); re-scored after phase 3 · Owner of the targets: [phases 3–6](plan.md#phases)

> Tóm tắt (VI): Bảng chấm điểm khung đọc của Book Keeper. Mỗi vùng có một danh sách check đo được, đánh
> dấu đạt hoặc chưa đạt; điểm = `1 + round(4 × số check đạt / tổng số check)`. Hiện tại: 3, 3, 3, 3, 3, 3,
> 3, 2. Mục tiêu sau phase 3–6: 5 ở cả tám vùng. ⌘F và VoiceOver không nằm trong phạm vi (quyết định của bạn
> ngày 2026-10-21), nên không có check nào cho hai mục đó.

## Rules for scoring

1. Each check is pass or fail, measured by the command or test named in its row. A check that was not
   measured is a fail, never a pass.
2. Score per area = `1 + round(4 × passed / total)`, so 0 passes is 1 and all passes is 5. Halves round up
   (2.5 → 3), so area 5 with 5 of 8 passing scores 4.
3. Re-score at the end of each phase from phases 3–6, in the "After" column, with the evidence: a test name,
   a command output, or a file in `evidence/`.
4. Out of scope by decision, so not in any area: ⌘F search in the book and VoiceOver (user, 2026-10-21);
   several windows at once (one local server and one chat per book, by design).
5. A check that needs a hand test in the Mac app (phase 5) counts as a fail until the user confirms it in writing.
   While any such check is open, areas 5, 6 and 7 cannot score above 4.

## What the app is, for the scorer

Book Keeper is a single `NSWindow` with a `WKWebView` (`macos/BookStudyAssistantApp.swift`) around a React
reader that draws each PDF page on a canvas (react-pdf). Book text keeps the PDF's fixed layout, so line length
and line height apply to the app's own prose (chat answers, chapter text). Page zoom is relative to the stage
width: the page is `(stage width − 48) × zoom`, capped at 1100 px (`PdfReader.tsx:373`), so 100 % already means
"fit width". The app has no bookmark list; it reopens each book at its last page and keeps highlights and
notes in "Ghi chú".

Baseline method: isolated test server (temporary data, fake models), Chrome, uncommitted `main` before phases
1–2; script [`evidence/reader-audit.mjs`](evidence/reader-audit.mjs), numbers
[`evidence/reader-audit-measurements.json`](evidence/reader-audit-measurements.json), contrast from the colour
tokens in `frontend/src/styles.css:3-36`.

## Summary

| # | Area | Checks | Baseline | Now (after phase 6) | Target | Work in |
|---|---|---|---|---|---|---|
| 1 | Readability | 5 | 2 pass → **3** | **5** (5 of 5) | 5 | [phase 4](phase-04-reading-surface.md), done |
| 2 | Contrast and background | 4 | 2 pass → **3** | **5** (4 of 4) | 5 | [phase 4](phase-04-reading-surface.md), done |
| 3 | Hierarchy and chrome | 4 | 2 pass → **3** | **5** (4 of 4) | 5 | [phase 3](phase-03-reading-mode-and-progress.md), done |
| 4 | States | 6 | 3 pass → **3** | **4** (5 of 6; 4f fails) | 5 | [phase 6](phase-06-states.md), 4f waiting for a decision |
| 5 | Keyboard and mouse | 8 | 3 pass → **3** | **4** (cap: 7 of 8 pass, 5g waiting for a hand check) | 5 | [phases 3](phase-03-reading-mode-and-progress.md), [4](phase-04-reading-surface.md), [5](phase-05-mac-shell-and-keys.md), done except 5g |
| 6 | Window | 4 | 2 pass → **3** | **3** (2 of 4; 6a and 6b wait for hand checks) | 5 | [phase 5](phase-05-mac-shell-and-keys.md), hand checks open |
| 7 | Accessibility | 5 | 2 pass → **3** | **4** (cap: 4 of 5 pass, 7c waits for a hand check) | 5 | [phases 4](phase-04-reading-surface.md) and [5](phase-05-mac-shell-and-keys.md), hand check open |
| 8 | Identity | 3 | 1 pass → **2** | **5** (3 of 3) | 5 | [phase 3](phase-03-reading-mode-and-progress.md), done |

These baseline numbers replace the first audit's hand scores (3, 4, 2, 3, 2, 2, 3, 3), which had no fixed
rubric. Area 1 also lost its "fit width" check: 100 % zoom already fits the width.

## Checks

### 1 · Readability

| Check | Baseline | Evidence | After |
|---|---|---|---|
| 1a. Chat answers (`.message-body`) and chapter text (`.chapter-body p`) are at least 16 px | fail | 15.5 px (`styles.css` `body`, measured) || pass · test `chat answers and chapter text are 16 px with 60 to 75 characters per line` |
| 1b. Their line height is 1.5–1.7 | pass | 1.65 and 1.62 || pass · same test (line height 1.6) |
| 1c. Their lines hold 60–75 characters at the default split and at the widest study pane (split 35 %) | fail | 77 and 78 at the default split || pass · same test (at the default split and at the widest study pane, 35 %; max-width 50ch) |
| 1d. The PDF page can be zoomed | pass | 60–180 % in 10 % steps, `PdfReader.tsx:400-402` || pass · unchanged |
| 1e. The zoom is kept per book across reloads | fail | `useState(1)`, `PdfReader.tsx:144` || pass · test `the zoom is kept per book across reloads, and a damaged value falls back to 100 percent` |

### 2 · Contrast and background

| Check | Baseline | Evidence | After |
|---|---|---|---|
| 2a. Every text and background token pair is at least 4.5:1 in light and dark | pass | lowest: accent on soft accent 4.69:1 (light) || pass · unchanged |
| 2b. No pure black or pure white UI background; the light canvas is warm | pass | dark canvas `#0F1A22`, light canvas `#FBFAF4` || pass · unchanged |
| 2c. In dark mode the PDF page canvas is dimmed so its white is 210–225 per channel (computed `filter` brightness 0.82–0.88) | fail | page `#FFFFFF`, 17.6:1 on the canvas ([`evidence/reader-dark-1440.png`](evidence/reader-dark-1440.png)) || pass · test `in dark mode the PDF page is dimmed and the text layer is not` |
| 2d. Text fields, selects and the page field have an edge of at least 3:1 against the surface | fail | `--app-border` 1.57:1 light, 1.86:1 dark || pass · test `text fields and the page field have an edge of at least 3 to 1 against the surface, in both schemes` |

### 3 · Hierarchy and chrome

| Check | Baseline | Evidence | After |
|---|---|---|---|
| 3a. A reading mode puts the first PDF page at y ≤ 80 at 1440 × 900 and at 720 × 450 | fail | no reading mode; y 174 and y 252 ([`evidence/reader-720x450-zoom200.png`](evidence/reader-720x450-zoom200.png)); split limited to 35–75 % (`Workspace.tsx:132`) || pass · `reading mode puts the first PDF page within 80 px…` (y 78 at 1440 × 900; ≤ 80 at 720 × 450) |
| 3b. The page position ("3 / 4") is visible in every reader layout | pass | reader toolbar, `PdfReader.tsx:396` || pass · unchanged |
| 3c. The library row shows how far through the book the reader is, as page of total and per cent | fail | "Đang ở trang 2" only || pass · `the library row shows the page and the percentage of progress` |
| 3d. Each screen has one visually primary action | pass | library "+ Thêm sách", chat "Gửi", dialogs one `button-primary` || pass · unchanged |

### 4 · States

| Check | Baseline | Evidence | After |
|---|---|---|---|
| 4a. Loading states say what is loading | pass | "Đang mở sách và lịch sử chat…", "Đang kiểm tra tệp…" || pass · unchanged |
| 4b. The empty library gives one sentence and one action | pass | [audit screenshot `01-empty-library`] "Chưa có sách" + "Chọn PDF" || pass · unchanged |
| 4c. A book that fails to open says so and offers a retry | pass | `Workspace.tsx:91`, PDF load errors via `showLoadError` || pass · unchanged |
| 4d. A broken PDF says it cannot be read and offers another file, not "(400)" | fail | [`evidence/import-error.png`](evidence/import-error.png); `locale.ts:694` falls back to the generic text || pass · tests `a PDF that cannot be read says so and offers another file` and the English version |
| 4e. The last page of a chapter says the chapter ends and offers to review it (opens the chapter card at its activities) | fail | no cue || pass · test `the last page of a chapter offers to review that chapter, and no other page does` |
| 4f. A 1200-page book prepares in under 15 s, jumps to a page in under 500 ms, and keeps one page in the DOM | fail (not measured) | measured only on 300 pages: 47 ms, one page || **fail** · test `a 1200-page book prepares in under 15 seconds…`: prepare 16.4 s (limit 15 s); jump 9 ms; one page in the DOM; 41 chapter ticks. Server parse alone measures 15.8–16.2 s (`evidence/prepare-breakdown.mjs`). Waiting for a decision. |

### 5 · Keyboard and mouse (⌘F out of scope)

| Check | Baseline | Evidence | After |
|---|---|---|---|
| 5a. ← and → turn pages from the reader stage | pass | `PdfReader.tsx:203-204`, measured || pass · unchanged |
| 5b. Space and ↓ scroll the page | pass | measured (scrollTop 0 → 330) || pass · unchanged |
| 5c. Page Up, Page Down, Home and End move to the previous, next, first and last page when the page cannot scroll further in that direction | fail | not handled in `PdfReader.tsx:186-206` || pass · test `Page Down, Page Up, Home and End move between pages…` |
| 5d. Esc closes the selection popover and the outline, and leaves reading mode | fail | popover and outline pass; reading mode does not exist || pass · `Meta+Backslash toggles reading mode, and Escape leaves it only when nothing else is open` |
| 5e. ⌘O (Ctrl+O elsewhere) opens the file chooser on the library | fail | measured: nothing || pass · test `Command+O on the library opens the file chooser…` (Chromium; WKWebView not yet checked by hand) |
| 5f. ⌘\ (Ctrl+\ elsewhere) toggles reading mode | fail | measured: nothing || pass · `Meta+Backslash toggles reading mode…` |
| 5g. The Mac app has ⌘W, ⌘+, ⌘−, ⌘0 and ⌃⌘F in its menus | fail | menu built in `BookStudyAssistantApp.swift:207-245` has none || pending hand check · code present (File ⌘W; View ⌘=, ⌘−, ⌘0; View ⌃⌘F); Swift type-check passes; not run in the app |
| 5h. A visible focus ring on every focusable control | pass | `:focus-visible` 2 px, `styles.css:66` || pass · unchanged |

### 6 · Window (several windows out of scope)

| Check | Baseline | Evidence | After |
|---|---|---|---|
| 6a. The window cannot be made smaller than 700 × 500 | fail | no `contentMinSize`, `BookStudyAssistantApp.swift:31-37` || pending hand check · `contentMinSize` 700 × 500 in code; not run in the app |
| 6b. Full screen from the menu and ⌃⌘F, not only the title-bar button | fail | no menu item || pending hand check · ⌃⌘F item in code; not run in the app |
| 6c. At 700 px wide the PDF reads without sideways scrolling | pass | page 638 px, overflow 0 || pass · unchanged |
| 6d. The window keeps its size and place across launches | pass | `setFrameAutosaveName`, `BookStudyAssistantApp.swift:37` || pass · unchanged |

### 7 · Accessibility (VoiceOver out of scope)

| Check | Baseline | Evidence | After |
|---|---|---|---|
| 7a. Reduce Motion removes the highlight flash animation | fail | `animation-name` still `annotation-flash` with `reducedMotion: "reduce"` (`styles.css:173`) || pass · test `reduced motion removes the highlight flash, and more contrast strengthens the dividers` |
| 7b. Increase Contrast (`prefers-contrast: more`) strengthens dividers and edges | fail | no such rule || pass · same test (contrast more) |
| 7c. The Mac app scales its interface to 200 %, and the layout holds at 720 × 450 CSS px | fail | no zoom in the app; layout at 720 × 450 holds (overflow 0) || pending hand check · layout at 720 × 450 passes (test `at 720 by 450 the library, the reader, reading mode, Settings and the add dialog fit…`); Mac zoom not run |
| 7d. No state relies on colour alone | pass | current chapter: border, fill, text; excluded thumbnail: dashed border; unverified citation: text || pass · unchanged |
| 7e. axe `wcag2a`, `wcag2aa`, `wcag21aa` report no violation on the reader, library and dialogs | pass | `zz-accessibility.spec.ts` || pass · unchanged |

### 8 · Identity

| Check | Baseline | Evidence | After |
|---|---|---|---|
| 8a. The app shows its own mark | pass | script BK wordmark and badge || pass · unchanged |
| 8b. The reading surface has an element of its own, in the brand colour | fail | plain react-pdf canvas || pass · `the chapter ribbon fills to the open page…` |
| 8c. Chapter boundaries are visible and usable from the reading surface | fail | chapter name in the toolbar only || pass · `the chapter ribbon…`: a tick moves to its chapter's first page |

## Not checked by this scorecard

VoiceOver and ⌘F (out of scope), the installed Mac app beyond what phase 5 asks the user to confirm by hand,
real books, and books over 1200 pages.
