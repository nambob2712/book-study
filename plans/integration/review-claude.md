# Review: integration (Claude)

Reviewer: Claude · 2026-10-12 · Covers the merge of nine branches into `main` (`b7b2dbd`) and the checks
run on the result.

> Tóm tắt (VI): Đã gộp chín làn vào `main`. 288 test backend và 12 bài test trình duyệt qua trên `main`.
> Một lỗi giao diện thật được tìm ra nhờ chạy trình duyệt và đã sửa. Một sự cố: chạy bộ test backend
> trong thư mục chính đã nâng cấp cơ sở dữ liệu thật sớm hơn dự định; không mất dữ liệu.

## What was merged

Parser comparison, test hardening, code layout, frontend split, selector fallback (merged by Claude,
no conflicts), then active recall, quiz variety, book questions and deconstruct (merged by Codex in a
separate clone, conflicts resolved there). Rejected attempts `lane/b1-active-recall` and
`lane/c1-deconstruct` were not merged. Migrations: 011 retrieval practice, 012 deconstruct, 013 book
questions.

## Checks Claude ran on the merged code

| Check | Result |
|---|---|
| Backend suite on `main` | **288 passed** |
| Typecheck and production build on `main` | exit 0 |
| Browser suite on `main`, system Chrome, no retries | **12 passed, 1 skipped** (capture-only) |
| Conflict markers in the tree | none |
| Migrations 10 → 13 on a temporary copy of the user's real database | no table's row count changed; backups 011–013 written; integrity and foreign keys clean |
| Real quiz regeneration on six chapters | passage-overlap pairs 4 → 0; see `plans/quiz-variety/review-claude.md` |

## Found in the browser and fixed

1. **Opening an answer's page collapsed the learner's chapter.** In "the book's questions", pressing the
   answer's page chip moved the reader to the appendix, and the Chapter tab then expanded the appendix
   chapter and unmounted the question card with its feedback and save button. Fixed in `1f0e2f4`: the
   chosen chapter stays open while the learner works in it. The same hazard was covered for free recall
   and deconstruct. Verified by the browser run above.
2. **A test expected a different English label** ("Save answer to Notes") from the interface's ("Save
   response to Notes"). The test was corrected.
3. **The legacy-language test raced the book list.** Fixed by waiting for the library to load.

## Incident

Running the backend suite in the main checkout migrated the user's real `data/app.db` from version 10 to
13, because importing `app.api` builds the app on the configured data directory. The migration wrote
`app.db.bak-011` (the pre-upgrade state) to `-013` first; books, messages and annotations counts are
unchanged and the integrity check is clean. A snapshot from 2026-10-11 13:49 also exists outside the
repository. The cause is being removed in `plans/followups`.

## Open

- No one has launched the installed Mac app since the merge; the user declined screen control, so this
  is theirs to check.
- "Reprocess to refresh text" has fake-provider and transaction tests only; no real-model run.
- Deconstruct, free recall and book-question grading have never run against a real model.
- The cost estimate shown before generating a comprehension check is now about three times the usual
  cost, because it covers possible retries.
- Feature screenshots under `plans/` were refreshed by the merged browser run; `plans/followups` stops
  tests rewriting them.

---

# Second batch (2026-10-12 to 2026-10-13)

> Tóm tắt (VI): Gộp năm việc vào `main`: sửa lỗi app Mac không mở được sách, giảm chi phí tạo câu hỏi,
> sửa trích dẫn, giữ vị trí trang khi tải lại, và rà khả năng truy cập. Mỗi việc đã qua ít nhất một vòng
> trả lại Codex. `main` tại `f83b1a7` qua toàn bộ kiểm tra.

## What was merged

| Task | Plan folder | Branch | Rounds returned to Codex | What settled it |
|---|---|---|---:|---|
| Books open in the Mac app (WebKit) | `plans/webkit-reader/` | on `main` (`d031d5d`) | 2 | WebKit smoke check with a before-fix failure; idle re-render and page-turn measurements |
| Quiz generation cost | `plans/quiz-cost/` | `lane/k-quiz-cost` | 1 | Real run on six chapters: USD 0.2336 against USD 0.4444 |
| Citation repair in chat answers | `plans/citation-repair/` | `lane/l-citation-repair` | 1 | Replay on complete pages of 92 saved answers: 5 changes, all correct |
| Reading position survives a reload | `plans/reader-save/` | `lane/n-reader-save` | 1 (rework to a simpler design) | 0 of 10 saves lost; the flaky test passes 10 of 10 |
| Accessibility | `plans/accessibility/` | `lane/m-accessibility` | 4 | Axe at 20 scan points in 4 combinations; keyboard walk-through; layout looked at |

## Gates on `main` at `f83b1a7` (run by Claude outside the sandbox)

| Gate | Result |
|---|---|
| `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` | 316 passed |
| `npm --prefix frontend run typecheck` | clean |
| `npm --prefix frontend run test:e2e` (builds first) | 23 passed, 1 skipped |
| `python3 scripts/webkit-smoke.py` | "WebKit smoke passed" |
| Installed app, page reloaded from its View menu | the user's book opens at its saved page with the six study tabs |

Real-model spend in this batch: USD 0.2477 (isolated ledger 6.520301 → 6.767995). No schema change;
the user's study database was not opened by any test or script.

## What went wrong on the way, and what caught it

- The first reader fix reloaded the whole PDF on every page turn, then rendered the text layer without
  end. The two new tests and the smoke check passed both times; the existing browser suite and two
  measurements caught them. Rule since then: run the whole browser suite before accepting a frontend
  change, and measure idle behaviour when rendering callbacks change.
- New browser specs written without a browser failed on first contact every time (accessibility: three
  rounds). Plan one repair round per new spec file.
- One plan (reader-save) asked for a stronger guarantee than the defect needed and got a migration, an
  API change and a quit hook back. Plans now state the smallest guarantee and name what must not change.

## Still open

- No screen-reader (VoiceOver) pass has been done.
- The citation repair has not been seen on a new real answer, and an extended citation chip has not
  been looked at in the browser.
- A chapter check can end with no question: a dropped level is not retried (see
  `plans/quiz-cost/review-claude.md`).
- `pagehide` saving when the Mac app quits was not exercised.
- Unchanged from the first batch: real-model runs of deconstruct, free recall and book-question
  grading; "reprocess to refresh text"; a restore-from-backup rehearsal.
