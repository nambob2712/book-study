# Review: webkit-reader (Claude)

2026-10-12 · Reviewer: Claude · Reviewed: uncommitted working tree on `main` (`78d9f16` + Codex's changes)

> Tóm tắt (VI): Bản sửa làm đúng việc chính: sách mở được trên WebKit và trong app Mac. Nhưng nó gây
> một lỗi mới: mỗi lần lật trang, app tải lại cả tệp PDF. Ngoài ra lỗi ở lớp liên kết của PDF giờ che
> mất cả trang, trước đây thì không. Trả lại Codex sửa hai điểm này.

## Verdict

`CHANGES_REQUESTED` — two findings, both introduced by this change. Everything else is accepted.

## What I ran (all outside the sandbox, on 2026-10-12)

| Check | Result |
|---|---|
| `python3 scripts/webkit-smoke.py` on this tree | exit 0: "Library and fixture book visible", "PDF text layer and study panel visible", "WebKit smoke passed" |
| Same runner against the frontend before the fix (lane K worktree, built from `e320018`) | exit 1: `TypeError: undefined is not a function (near '...e of t...')`. The runner detects the original defect. |
| `playwright test tests/reader-compatibility.spec.ts --project=study-flows --no-deps` | 2 passed |
| Installed app (`~/Applications/Book Keeper.app`, server on 8765 serving the rebuilt `frontend/web-out`) | The window shows the user's book open at PDF page 28 with the study panel. Before the fix it showed "Không mở được sách." every time. I read the window only; it was minimized and I did not click through it again. |
| [page-turn-probe.mjs](page-turn-probe.mjs) (Chrome, isolated test server on port 8791) | This tree: `{"documentElementSurvivedPageTurn":false,"pdfRequestsBeforeTurn":1,"pdfRequestsAfterTurn":2}`. Before the fix: `{"documentElementSurvivedPageTurn":true,"pdfRequestsBeforeTurn":1,"pdfRequestsAfterTurn":1}` |

Not rerun by me: the full browser suite and the backend suite. Codex reports 292 backend tests passed.

## Findings

### 1. Turning a page reloads the whole PDF (blocking)

`frontend/src/components/PdfReader.tsx`: the new boundary is `<LazyErrorBoundary key={readerKey}>` and
`readerKey` contains `page`. A page turn therefore unmounts and remounts `<Document>`, which opens the
PDF again. Before this change only `<Page key={page}>` remounted. Measured above: one extra request for
the PDF per page turn and a new document element. On the user's 505-page book this means a reload and
the "Đang mở PDF…" notice on every page turn.

Required: for the same book and the same render attempt, `<Document>` stays mounted across page turns.
An error notice from one page must still not carry over to another page or book. Add a browser test
that turns a page and fails if the document element is replaced or the PDF is requested again.

### 2. A failing link layer now hides the page (blocking)

`onGetAnnotationsError` and `onRenderAnnotationLayerError` call `showLoadError`, which replaces the page
with the error notice. Before this change such a failure was only logged and the page stayed readable.
A PDF with one malformed link would become unreadable in the app, and Retry would fail the same way.

Required: failures of the annotation (link) layer do not replace the page. Page load, canvas and text
failures keep the current notice.

## Accepted

- Polyfill module, loaded first in `main.tsx` and at the top of the worker entry; all three PDF entry
  points use the wrapped worker. No new dependency.
- `formatDate`: database timestamps are parsed as UTC, unparseable input is returned unchanged.
- The error notice is keyed by book, page and render attempt, so Retry and navigation clear it.
- `scripts/webkit-smoke.py`: uses a free port other than 8765, temporary data, no model keys.

## Notes for the record

- The PDF library version and the text-layer code are unchanged since the baseline commit `c2a9804`, so
  the incompatibility predates the nine-lane merge. How the old build looked in the Mac app was not
  measured.
- This checkout also holds uncommitted files from a separate task (`plans/japanese-video/`,
  `video-japanese/`, `docs/video-script-ja.md`, a change in `docs/video-script-hybrid-answering.md`).
  They are not part of this review and must not be touched or committed with this change.

---

# Round 2 (same day, after the repair)

> Tóm tắt (VI): Hai lỗi ở vòng 1 đã hết. Nhưng khi chạy cả bộ test trình duyệt, tôi phát hiện bản sửa
> làm lớp chữ của trang PDF bị vẽ lại liên tục không dừng: 135.210 lần thay đổi DOM trong 3 giây đứng
> yên (bản cũ: 0). Hậu quả: không bôi chọn chữ được, không tô sáng trích dẫn được, tốn CPU. Lỗi này có
> từ bản sửa đầu tiên; vòng 1 tôi chưa chạy cả bộ nên chưa thấy. Trả lại Codex.

## Verdict

`CHANGES_REQUESTED` — finding 3 is blocking. Findings 1 and 2 are closed.

## What I ran on the repaired tree

| Check | Result |
|---|---|
| `python3 scripts/webkit-smoke.py` | exit 0, "WebKit smoke passed" |
| [page-turn-probe.mjs](page-turn-probe.mjs) | `{"documentElementSurvivedPageTurn":true,"pdfRequestsBeforeTurn":1,"pdfRequestsAfterTurn":1}` — finding 1 closed |
| Annotation error callbacks | removed — finding 2 closed |
| `npm --prefix frontend run test:e2e` | **2 failed, 7 passed, 7 did not run** |
| [churn-probe.mjs](churn-probe.mjs): DOM mutation records under `.reader-document` during 3 idle seconds on page 1 | this tree: `{"domMutationRecordsIn3s":135210,"spansNow":0}`; before the fix (lane K worktree): `{"domMutationRecordsIn3s":0,"spansNow":2}` |

The two failures, both deterministic (rerun alone, same result):

```
book-flow.spec.ts:34  thêm sách, chat, mở trích dẫn và giữ lịch sử sau khi tải lại
  Error: page.evaluate: Error: Could not find rendered PDF text: Alpha is a practical   (selectPdfText, line 18)
book-flow.spec.ts:453 English and Vietnamese UI stay separate, with citation highlight and page fallback
  expect(locator('[data-citation-highlight=true]').first()).toBeVisible()  → element(s) not found   (line 504)
```

## Finding 3. The text layer re-renders without end (blocking)

The text layer is emptied and rebuilt continuously while the page is idle. A text-layer dump taken
right after the text first appears shows an empty `react-pdf__Page__textContent` element. Selecting
text, highlighting and citation highlights depend on stable spans, so they fail; the page also burns
CPU for as long as it is open. The new tests and the smoke runner pass because they only wait for the
text to be present at some moment.

Likely cause, from reading the code, not yet proven: `showLoadError` is a new function on every render
and is passed to `<Page>` as `onLoadError`, `onRenderError`, `onGetTextError` and
`onRenderTextLayerError`. `onRenderTextLayerSuccess` calls `setRenderEpoch`, which re-renders
`PdfReader`, which hands `<Page>` new callback identities, which makes React-PDF render the text layer
again, and so on. Before the fix the only callback was the stable `onTextRendered`.

Required:

1. Once a page has rendered, its text layer stays untouched while nothing changes. Prove the cause
   before fixing it, and say what it was.
2. A browser test fails on this defect: after the page text appears, the text layer has spans and no
   DOM mutation happens under `.reader-document` during an idle interval.
3. `scripts/webkit-smoke.swift` fails on it too: after the text appears, sample again after an idle
   interval and require the same non-empty text layer with no mutations in between.
4. The whole existing browser suite passes unmodified. You cannot run it; I will.

## Process note (mine)

In round 1 I accepted the change after the two new tests and the smoke runner. The full browser suite
would have shown this. I now run the full suite before accepting any frontend change.

---

# Round 3 (2026-10-12, after the second repair)

> Tóm tắt (VI): Vòng lặp vẽ lại đã hết và đã có bài test chặn nó. Tôi chấp nhận bản sửa và commit. Còn
> một việc tách riêng: nếu tải lại trang trong vài mili-giây sau khi nhảy trang, lần lưu "trang đang đọc"
> có thể bị mất. Lỗi tranh chấp này có sẵn trong mã lưu trang, không nằm trong phần vừa sửa, nhưng bản
> sửa làm nó lộ ra và khiến một bài test cũ chập chờn.

## Verdict

`ACCEPTED_WITH_FOLLOW_UP`. Finding 3 is closed. Finding 4 goes to its own task (`plans/reader-save/`).

## What I ran

| Check | Result |
|---|---|
| `python3 scripts/webkit-smoke.py` | exit 0: "PDF text layer and study panel visible without idle mutations", "WebKit smoke passed" |
| [churn-probe.mjs](churn-probe.mjs) | `{"domMutationRecordsIn3s":0,"spansNow":2}` (was 135,210 and 0) |
| [page-turn-probe.mjs](page-turn-probe.mjs) | document element kept, PDF requests 1 → 1 |
| `npm --prefix frontend run test:e2e`, first run | 12 passed, 1 skipped, **4 failed**: the four `reader-compatibility` tests, strict-mode violation on a library row |
| Same, after my one-line-per-test change (below), three runs | 16 passed + 1 skipped; **1 failed** (`book-flow.spec.ts:34`, line 167); 16 passed + 1 skipped |

Cause recorded by Codex for finding 3 and consistent with the measurements: `showLoadError` changed
identity on every render, which made React-PDF render the text layer again after each
`onRenderTextLayerSuccess`. It is now memoised on the book, page and render attempt.

## Change I made myself

`frontend/tests/reader-compatibility.spec.ts`: the four tests opened their book by clicking the library
row whose title matches the fixture title. Other tests in the suite add books with the same title, so
the locator matched several rows. Each test now opens `/#/book/<id>` directly. No assertion changed.

## Finding 4. A last-page save can be lost on reload (follow-up, not caused by this change)

`book-flow.spec.ts:34` jumps to page 3 with the page field, clicks a citation chip for page 2, checks
the field shows 2, reloads, and expects page 2. On this tree it fails with "3" in 6 of 8 runs when run
alone and in 1 of 3 full-suite runs; on the tree before the fix, 0 of 8.

Mechanism, from the code and [save-race-probe.mjs](save-race-probe.mjs): `pageChange` in
`frontend/src/hooks/useWorkspaceState.ts` sends saves one at a time. Clicking away from the page field
blurs it, which commits page 3 a second time and starts a second save of 3. The click then asks for
page 2, which waits for that request to return. A reload inside that window (about 10–15 ms here)
drops the save of page 2. The probe (page 3 by field, previous-page button, reload, ten rounds) lost
2 of 10 saves on this tree and 0 of 10 before the fix. The saving code is unchanged by this task; the
page change now reaches the screen slightly earlier relative to the request, so the test's reload wins
the race more often. I did not measure why it is earlier.

For a reader this means: turning a page and closing the app within a few milliseconds can leave the
previous page as the saved position. Low impact, but the suite is not stable until it is fixed.
