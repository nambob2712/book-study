# Phase 5: The Mac shell and the keyboard

Status: done for the web part and for the Swift type-check 2026-10-21; the Mac hand checks (Task 5.1 step 3) are still open · Depends on: [phase 4](phase-04-reading-surface.md) gate passed · Effort: about 3 hours ·
Raises: area 5 (to 5, with phase 3's 5d and 5f), area 6 (3 → 5), check 7c of area 7 — see
[the scorecard](reader-scorecard.md)

> Tóm tắt (VI): App Mac có menu Tệp (⌘W), menu Xem có phóng to, thu nhỏ, cỡ thật (⌘+, ⌘−, ⌘0, được nhớ sau
> khi mở lại) và toàn màn hình (⌃⌘F), cửa sổ tối thiểu 700 × 500. Trong trang: ⌘O mở chọn tệp ở thư viện;
> Page Up/Page Down/Home/End chuyển trang khi trang không cuộn tiếp được. Không làm ⌘F. Không cài lại app
> của bạn: phần kiểm bằng tay trong app Mac là việc của bạn sau khi tự cài.

## How to work in this phase

Same method as [phase 3](phase-03-reading-mode-and-progress.md#how-to-work-in-this-phase) for the web parts.
For Swift there is no automated UI test in this repo; the gate is a type-check plus a short list the user
checks by hand. Plan rule 2: only `macos/BookStudyAssistantApp.swift` may change under `macos/`, and
`scripts/install-mac-apps.sh` must not be run, because it replaces the app the user has installed.

## Failure Protocol
If any Verify step does not meet its stated pass condition, STOP this phase.
Do not improvise a fix, retry blindly, or reason around the failure.
Spawn the `kongming` subagent for next-step counsel and pass:
- the phase and task id,
- what you attempted (the steps you ran),
- the exact command and its full output,
- the pass condition it failed to meet.
Apply kongming's guidance, then re-run the Verify step.
If `kongming` cannot be spawned in this environment, STOP and report the same
failure evidence to the user. Never continue by self-reasoning.

---

### Task 5.1 — Menus, zoom, full screen and minimum size in the Mac app (checks 5g, 6a, 6b, 7c)

- Behaviour, all in `macos/BookStudyAssistantApp.swift`:
  - A "Tệp" menu between the app menu and "Sửa", with "Đóng cửa sổ" ⌘W → `performClose:`. Closing the only
    window already quits the app (`applicationShouldTerminateAfterLastWindowClosed`), which keeps today's
    behaviour, including the existing busy-books confirmation in `applicationShouldTerminate`.
  - In "Xem" (built at line 230), above "Tải lại": "Phóng to" ⌘+ (with a hidden alternate ⌘= so the key works
    without Shift), "Thu nhỏ" ⌘−, "Cỡ thật" ⌘0. They change `webView.pageZoom` in steps of 0.1, clamped to
    0.8–2.0, and save it in `UserDefaults` under `BookKeeperPageZoom`; the value is applied when the web view is
    created. Then a separator and "Vào toàn màn hình" ⌃⌘F → `toggleFullScreen:` (target the window).
  - `win.contentMinSize = NSSize(width: 700, height: 500)` right after the window is created (line 31-37),
    and `win.collectionBehavior.insert(.fullScreenPrimary)`.
  - Do not give any Swift menu item ⌘O: a menu key equivalent is taken before the page sees the key, and the
    page needs a real key press to open its file chooser (Task 5.2).
- Verify:
  1. `xcrun --sdk macosx swiftc -typecheck -swift-version 5 -parse-as-library -sdk "$(xcrun --sdk macosx --show-sdk-path)" -module-cache-path "$TMPDIR/swift-module-cache" macos/BookStudyAssistantApp.swift`
     exits 0 (it exits 0 on today's file; checked 2026-10-21).
  2. `rg -n 'contentMinSize|toggleFullScreen|performClose|pageZoom|BookKeeperPageZoom' macos/BookStudyAssistantApp.swift`
     lists each name at least once.
  3. Hand checks for the user after they reinstall the app themselves (`scripts/install-mac-apps.sh`): ⌘+ three
     times makes text visibly larger and the setting survives quit and relaunch; ⌘0 restores it; ⌃⌘F enters and
     leaves full screen; the window cannot be dragged smaller than 700 × 500; ⌘W closes the window (and, with a
     book processing, asks first). Record each as "đã kiểm" or "chưa kiểm" in the scorecard; an unchecked item is
     a fail for 5g, 6a, 6b and 7c.

### Task 5.2 — ⌘O on the library (check 5e)

- Behaviour: on the library screen (no book open, no dialog open), Meta+O (Ctrl+O off macOS) calls the same
  action as "+ Thêm sách": it records the opener and clicks the hidden file input (`App.tsx:171`, `onAdd`), and
  calls `preventDefault()` so the browser's own Open dialog does not appear. Ignore the key inside text fields
  and while a dialog is open.
- Files: `frontend/src/App.tsx`.
- Test to write first: on the library, `page.keyboard.press("ControlOrMeta+O")` produces a `filechooser`
  event (`page.waitForEvent("filechooser")`); with the Settings dialog open it does not (wait 1 s, expect none).
- Verify: the test passes.

### Task 5.3 — Page Up, Page Down, Home and End (check 5c)

- Behaviour, in the reader's existing key handler (`PdfReader.tsx:186-206`, same guards: not in text fields,
  buttons, tabs or the separator, no modifier keys):
  - Page Down: if the stage can still scroll down (`scrollTop + clientHeight < scrollHeight − 1`), let the
    browser scroll; otherwise go to the next page and scroll the stage to its top.
  - Page Up: if `scrollTop > 0`, let the browser scroll; otherwise go to the previous page and scroll the stage
    to its bottom.
  - Home and End: first and last page (`preventDefault()`).
  - Space and ↓ keep today's behaviour (scroll only).
- Files: `frontend/src/components/PdfReader.tsx`.
- Tests to write first, on the 300-page fixture at 1440 × 900 with the stage focused: from page 10 scrolled to
  the bottom, Page Down → page 11 with `scrollTop` 0; from page 11 at the top, Page Up → page 10 with
  `scrollTop` at its maximum; End → page 300; Home → page 1; in the page field, Home moves the caret and does not
  change the page.
- Verify: the tests pass; `reader-save.spec.ts` (page saving) still passes.

### Task 5.4 — Layout at 200 % (the web half of check 7c)

- Behaviour: none to add if it already holds; this task proves it. At 720 × 450 CSS px (a 1440 × 900 window at
  200 % zoom) the library, the reader, the reader in reading mode, Settings and the add-book dialog have no
  sideways scroll, every primary action is reachable by scrolling the dialog body, and in reading mode the first
  PDF page starts at y ≤ 80.
- Test to write first: one test that visits those five screens at 720 × 450 and asserts
  `document.documentElement.scrollWidth ≤ innerWidth + 1` on each, the dialog primary button is visible after
  `scrollIntoViewIfNeeded()`, and the reading-mode page position. If it already passes, say so in the report; it
  is a regression guard, not proof of a change.
- Verify: the test passes.

### Task 5.5 — Phase 5 gate

1. The Swift type-check from Task 5.1 — exits 0.
2. `npm --prefix frontend run typecheck` — exits 0.
3. `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — `316 passed`.
4. `npm --prefix frontend run build` — contains `built in`.
5. `npm --prefix frontend run test:e2e` — `1 skipped`, no `failed`, passed count up by the tests added.
6. `python3 scripts/webkit-smoke.py` — `WebKit smoke passed`.
7. Fill "After" for areas 5 and 6 and row 7c in [the scorecard](reader-scorecard.md). Rows that depend on the
   hand checks stay "fail (chưa kiểm)" until the user confirms them; report which ones are waiting.
