# Review: accessibility (Claude) — browser round 1

2026-10-12 · Reviewer: Claude · Reviewed: uncommitted working tree on `lane/m-accessibility`

> Tóm tắt (VI): Tôi chạy 5 bài test trình duyệt mới bằng Chrome: cả 5 đều thất bại, 8 bài cũ vẫn qua.
> Có ba lỗi thật (độ tương phản chữ trong hộp thêm sách, tiêu điểm không quay về nút Cài đặt, bài test
> bàn phím không tìm thấy nút "Nhớ lại tự do") và một vấn đề thiết kế bài test khiến phần lớn điểm quét
> chưa chạy tới. Trả lại Codex sửa; sau đó tôi chạy lại.

## Verdict

`CHANGES_REQUESTED`. This is the first time these specs met a browser, so a second round was expected.

## What I ran (Chrome, outside the sandbox, ports 8766/8767 free)

```
cd frontend && FASTEMBED_CACHE_PATH=…/data/models ./node_modules/.bin/playwright test --project=study-flows tests/zz-accessibility.spec.ts tests/zz-keyboard.spec.ts
5 failed, 8 passed (2.1m)
```

Complete output: [browser-run-1.txt](browser-run-1.txt). The 8 passing tests are the dependencies that
ran first (existing flows), so nothing existing broke.

## Findings

### 1. Contrast in the add-book dialog (real accessibility defect)

Axe `color-contrast`, impact serious, in all four language and scheme combinations, on the thumbnails
of pages excluded from AI:

- light scheme: `.thumbnail-caption`, `.thumbnail-uncertain`, `.thumbnail-reason`
- dark scheme: `.thumbnail-uncertain`, `.thumbnail-reason`

Required: these texts reach 4.5:1 against their actual background in both schemes while an excluded
page still looks visibly different from an included one. Check the same classes in the edit-pages
dialog, which reuses them and has not been scanned yet (see finding 4).

### 2. Focus does not return to the Settings button (real defect, all four combinations)

After closing the Settings dialog, `getByRole('button', { name: 'Cài đặt' | 'Settings' })` is not
focused (spec line 86).

Likely cause, from reading the code, not yet proven: the Settings dialog is lazy. `App.tsx` first
mounts a fallback `DialogShell` inside `Suspense`, then replaces it with the real dialog's
`DialogShell`. The second shell runs `onOpenAutoFocus` after the first one has taken and released
focus, so `document.activeElement` is no longer the trigger and the stored opener is wrong. The
add-book path does not have this problem because it passes an explicit opener.

Required: the opener is recorded when opening is requested, not when a shell mounts, for every dialog
that can be shown through a `Suspense` fallback. Verify the same for the edit-pages dialog.

### 3. Keyboard walk-through cannot find "Nhớ lại tự do" (test or app, to be determined)

`zz-keyboard.spec.ts:40`: after "Bắt đầu đọc" and the "Chương" tab, the chapter section containing
"Chapter One" shows no button named "Nhớ lại tự do" within 30 s. The existing
`frontend/tests/retrieval-practice.spec.ts` reaches free recall successfully; compare how it gets there
(chapter state, expansion, waiting for processing) and make this spec do the same without mouse-only
steps in the keyboard part.

### 4. One hard failure hides most scan points (test design)

The axe checks are soft, but the focus assertions are hard, so each scenario stopped at Settings.
Roughly 14 of the 20 scan points per scenario have not run yet, and more violations are likely.

Required: make the per-step focus assertions soft as well (keep hard assertions only where the scenario
cannot continue), so one run reports every violation and every focus failure with its label.

## What I did not check

Rendered layout at 375 px and at the narrowest split, and a screen reader. I will look at the layout
once the specs run to the end.

## Note on integration

`main` now has an uncommitted fix in `frontend/src/components/PdfReader.tsx`, `AddBookDialog.tsx` and
`EditPagesDialog.tsx` (PDF worker import, reader-local error notice). Claude merges and resolves the
overlap; do not try to reproduce those changes here.

---

# Browser round 2 (2026-10-13, after the first repair)

> Tóm tắt (VI): Hai lỗi vòng 1 đã hết: độ tương phản và tiêu điểm quay về nút Cài đặt. Các bài test giờ
> chạy tới cuối và lộ ra hai lỗi còn lại: một danh sách sai cấu trúc ở 6 điểm quét (nhiều khả năng do
> thuộc tính mới thêm vào thông báo nổi), và bài test bàn phím không chuyển được sang thẻ "Chương" bằng
> phím mũi tên.

## Verdict

`CHANGES_REQUESTED`. Complete output: [browser-run-2.txt](browser-run-2.txt). Page snapshots at the
point of failure: the three `browser-run-2-context-*.md` files beside it.

```
5 failed, 8 passed (2.2m)
```

## Closed

- Finding 1 (contrast): no `color-contrast` violation at any scan point, both schemes, both languages.
- Finding 2 (Settings focus): no focus assertion failed.
- Finding 4 (test design): the scenarios now run to the end; 6 scan points fail, the others pass.

## Finding 5. Axe `list`, impact serious, node `ol` (all four combinations)

At the scan points "notes with a saved answer", "free recall draft", "free recall result",
"deconstruct list", "deconstruct session" and "narrow study panel".

Likely cause, not proven: Radix renders the toast viewport as `<ol>` and each toast as `<li>`. This
lane added `role="status"` to `Toast.Root` in `App.tsx`, so the `<li>` is no longer a list item and the
`<ol>` has a child that is not one. The violation appears at exactly the points that follow an action
which shows a toast. Radix Toast already announces its content through its own live region.

Required: no `list` violation at any scan point, and a toast is still announced to assistive
technology. If you keep an explicit role, put it where it does not break the list structure. State how
the announcement works after your change.

## Finding 6. Keyboard walk-through: ArrowRight does not reach the "Chương" tab

`zz-keyboard.spec.ts:57`. The test tabs to the selected tab, presses Home ("Trò chuyện" becomes
selected, line 54 passes), presses ArrowRight twice, and "Chương" is not selected.

Unknown whether the app or the test is wrong. Two things to check in the code: whether a key handler
other than the tab list reacts to ArrowRight while a tab has focus (the reader has a window-level
handler), and whether the tab list's horizontal scrolling added in this lane interferes with roving
focus. The snapshot file shows the focused element and tab states at the failure.

Required: with a tab focused, ArrowRight and ArrowLeft move between the six tabs and nothing else on
the page reacts. The walk-through passes without a mouse-only step.

---

# Browser round 3 (2026-10-13, after the second repair)

> Tóm tắt (VI): Cả 5 bài test mới và toàn bộ bộ test cũ đều qua. Tôi xem thêm bố cục ở 375 px và khi
> khung học hẹp nhất: sáu thẻ cuộn ngang được, không tràn trang. Còn một điểm về hình thức: thanh kéo
> chia khung giờ rộng 24 px (trước là 7 px). Nhờ Codex giữ vùng bấm 24 px nhưng trả lại bề ngoài mảnh.

## Verdict

`ACCEPTED_WITH_ONE_CHANGE` (finding 7). Committed on the lane branch as it stands.

## What I ran

| Check | Result |
|---|---|
| The five new tests (`zz-accessibility`, `zz-keyboard`) with their dependencies | 13 passed; output in [browser-run-3.txt](browser-run-3.txt) |
| `npm --prefix frontend run test:e2e` | 17 passed, 1 skipped |
| `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` | 292 passed |
| Axe, 4 language and scheme combinations × 20 scan points | no serious or critical violation |

Findings 5 and 6 are closed.

## Layout, looked at by me (Chrome, fixture book)

- 375 × 812: the six tabs keep their full labels (widths 68–100 px, height 54 px), the tab row scrolls
  horizontally (content 499 px in a 375 px row), a focused tab is scrolled into view, and the page
  itself has no horizontal overflow.
- 1280 × 800 with the study pane at its narrowest (splitter at its maximum, 75): the pane is 296 px
  wide, three tabs are visible and the rest are reachable by scrolling the row.

Not done: a screen-reader pass. Axe and the keyboard walk-through do not replace it.

## Finding 7. The splitter became a 24 px band (change requested, small)

`.split-handle` went from 7 px to 24 px wide. Measured: 24 px on this branch, 7 px on `main`. It takes
17 px from the two panes and turns into a wide dark band on hover and focus. The target-size goal is
met by the hit area, not by the painted width.

Required: the splitter looks as it did (about 7 px, same colours, same hover and focus colours) while
its pointer target is at least 24 px wide, the way the annotation marks were handled in this lane. The
keyboard behaviour and ARIA values stay as they are.

## Finding 7 closed (2026-10-13)

Measured after the change: the painted bar is 7 px wide again (`::before`), the element that receives
the pointer is 24 px wide and overlaps the pane edges through negative margins, so the panes keep
their width. `npm --prefix frontend run test:e2e`: 17 passed, 1 skipped.

Remaining before the merge into `main`: `main` has since changed `PdfReader.tsx`,
`AddBookDialog.tsx`, `EditPagesDialog.tsx` and the page-save code; the overlap has to be merged and the
whole suite, the WebKit smoke check and the reader probes rerun on the merged tree.

---

# Merge of `main` into this lane (2026-10-13)

Claude started `git merge main --no-commit` in this worktree. Four files have one conflict block each:
`README.md`, `plans/book-study-mvp/decisions.md`, `frontend/src/components/DeconstructView.tsx` and
`frontend/src/components/PdfReader.tsx`. Codex resolves them in the working tree; Claude stages,
verifies and commits.

What must hold after the resolution (each is checked by a test or a measurement on `main`):

1. Everything this lane did for accessibility stays: names, states, live announcements, focus return,
   keyboard paging of the PDF stage, 24 px targets, the splitter as accepted in finding 7.
2. From `main`, in the reader:
   - the PDF worker is imported from `../pdf-worker.ts?worker&url` in all three places;
   - `<Document>` stays mounted across page turns (its key is the book and the render attempt), and
     the error boundary wraps only the page subtree;
   - every callback passed to `<Document>` and `<Page>` has a stable identity between renders
     (`showLoadError` is memoised); an unstable one makes the text layer render without end;
   - page load, canvas and text-layer failures show the reader-local notice; annotation-layer
     failures do not replace the page.
3. From `main`, elsewhere: the two cost figures in the quiz and deconstruct confirmations, the
   citation repair, the page-save queue in `useWorkspaceState.ts` (already merged without conflict;
   check that this lane's focus changes in that hook still work with it).
4. `README.md` and `decisions.md`: keep the text of both sides.

## Merged tree verified (2026-10-13)

Verdict: `ACCEPTED` for merge into `main`.

| Check on this lane after merging `main` and resolving the four conflicts | Result |
|---|---|
| Conflict markers | none |
| Reader invariants from `main` | worker import in all three places; `<Document>` keyed by book and render attempt; boundary around the page subtree; `showLoadError` memoised; no annotation-layer error handlers |
| Typecheck, build | clean |
| Backend suite | 316 passed |
| `npm --prefix frontend run test:e2e`, twice | 23 passed, 1 skipped, both times ([run 1](browser-run-merged-1.txt), [run 2](browser-run-merged-2.txt)) |
| `python3 scripts/webkit-smoke.py` | "WebKit smoke passed" |
| Idle re-render measurement, page-turn measurement | 0 DOM mutations in 3 s; document kept, PDF requested once |
| Lost-save measurement | 0 of 10 |
| Splitter by pointer and keyboard (before the merge) | drags from both edges of the 24 px target; ArrowLeft moves it |

Still not done by anyone: a screen-reader pass (VoiceOver). Axe covers what can be detected
automatically; it does not show how the app sounds.
