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
