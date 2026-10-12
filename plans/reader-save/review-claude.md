# Review: reader-save (Claude)

2026-10-13 · Reviewer: Claude · Reviewed: uncommitted working tree on `lane/n-reader-save`

> Tóm tắt (VI): Cách sửa này lớn hơn nhiều so với lỗi cần sửa: thêm cột vào cơ sở dữ liệu, đổi API, lưu
> ý định vào trình duyệt, và chặn việc thoát app Mac cho tới khi lưu xong (có thể từ chối thoát). Lỗi
> gốc hẹp hơn thế. Trả lại Codex làm bản đơn giản: không đổi cơ sở dữ liệu, không đổi API, không đụng
> app Mac. Một phần lỗi là do tôi viết yêu cầu quá rộng trong kế hoạch.

## Verdict

`CHANGES_REQUESTED` before any browser run. I did not execute V1–V4 on this tree, because the design
changes first.

## Finding 1. Quitting the Mac app can be refused (blocking)

`macos/BookStudyAssistantApp.swift` now routes window close and Cmd+Q through a wait of up to ten
seconds on the web view and, when the flush is not confirmed, cancels the quit and shows an alert.
Quitting also stops the server, so a refused quit leaves the user with an app that will not close.
A lost last-page position is a small loss; an app that refuses to quit is a larger one. A change in the
wrapper also needs a reinstall into `~/Applications`, which this task may not do.

Required: no change under `macos/`. Revert the file to `main`.

## Finding 2. Migration, API change and stored intents are more than the defect needs (blocking)

The plan said: no backend change unless the endpoint cannot support the fix as it is, and say so first.
The tree adds migration 014 (`last_page_save_seq`), a sequenced update in the reader endpoint, a
`localStorage` intent per book that is replayed on the next load, and two `window.bookKeeper*` globals.

The defect has two narrow causes, both in the frontend:

1. Enter followed by blur commits the same page twice, so a request is in flight when the next page is
   asked for, and that page has to wait.
2. A page that is still waiting is never sent when the document goes away.

The one-at-a-time queue already gives the server the pages in the order they were requested. Sending
each page as its own parallel request is what created the need for a sequence number.

Required design:

- Keep the one-at-a-time queue in `pageChange`.
- Committing the page that is already current sends nothing.
- Saves are sent so that the browser completes them after unload (`keepalive`).
- On `pagehide`, if a page is still waiting, send it once in the same way.
- No migration, no change to `backend/`, no `localStorage`, no `window` globals, no README text about
  quitting. Revert those parts to `main`.

## My part in this

Plan change 3 said "whatever the interleaving, the server ends with the most recently requested page",
and change 1 named quitting the Mac app. That asked for a stronger guarantee than the defect needs and
I withdraw both. The guarantee to deliver is: pages requested in one open document reach the server in
order, and the last one is not dropped by a reload or close of that document. Two requests on separate
connections could still, in theory, be handled out of order by the server; accept that and say so in
the evidence.

## Keep

`frontend/tests/reader-save.spec.ts` (ten immediate reloads; one save for Enter plus blur), if both
tests still describe the simpler design. Change them only where they depend on removed internals, and
say what changed.

## Acceptance after the rework (unchanged from the plan, run by Claude)

V1 and V2 pass; `plans/webkit-reader/save-race-probe.mjs` loses 0 of 10; `book-flow.spec.ts:34` passes
10 of 10 alone; the full suite is green three times; `python3 scripts/webkit-smoke.py` passes.

---

# Round 2 (2026-10-13, after the rework)

> Tóm tắt (VI): Bản làm lại chỉ sửa một tệp giao diện, không đụng cơ sở dữ liệu, API hay app Mac. Mọi
> phép kiểm đều qua: không còn mất lần lưu, bài test cũ qua 10/10 lần, cả bộ test qua 3 lần liên tiếp.

## Verdict

`ACCEPTED`.

## What changed

Only `frontend/src/hooks/useWorkspaceState.ts` (plus the new spec): the queue remembers the current
page and ignores a commit of the same page; a page still waiting is sent once on `pagehide`. The save
request already used `keepalive` on `main`, so no change was needed in `frontend/src/api.ts`. Nothing
under `backend/` or `macos/` differs from `main`; migration 014 and the stored intents are gone.

## What I ran (Chrome and WKWebView, outside the sandbox)

| Check | Result |
|---|---|
| `tests/reader-save.spec.ts` on this tree | 2 passed |
| The same two tests against `main` at `a6d162d` ([negative-control.config.ts](negative-control.config.ts), run from `frontend/`) | 2 failed: saved page 3 instead of 2; two saves instead of one. The tests detect the defect. |
| `plans/webkit-reader/save-race-probe.mjs` | `{"lostSavesOf10":0}` (was 2 of 10) |
| `book-flow.spec.ts:34` alone, ten times | failed 0 of 10 (was 6 of 8) |
| `npm --prefix frontend run test:e2e`, three times | 18 passed, 1 skipped, each time |
| `python3 scripts/webkit-smoke.py` | "WebKit smoke passed" |
| Backend suite, typecheck, `git diff --check` | 292 passed; clean; clean |

## Limits

- Two requests on separate connections could in theory be handled by the server out of order. Not
  observed; accepted.
- V1 checks the saved page through the API and then reloads again, because the first document after a
  reload can ask for the book before the last save has been applied. A reader who reloads within a few
  milliseconds can therefore still see the previous page once; the position on the server is correct.
- `pagehide` in the Mac app's web view when the app quits was not exercised.
