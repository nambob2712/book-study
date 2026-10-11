# Review: upkeep (Claude, independent)

Reviewer: Claude · 2026-10-11 · Reviews [plan.md](plan.md) K1–K6 against the working tree and [evidence.md](evidence.md).

> Tóm tắt (VI): Chấp nhận, không có lỗi chặn. Việc tách backend không đổi API (đã so tài liệu OpenAPI
> và thứ tự 35 route với bản trước). Sao lưu thật đã chạy và được kiểm lại. Một lỗi cũ lộ ra trong lúc
> Codex chạy test: ước tính chi phí báo "đã cache" sai trong giờ đầu sau khi máy khởi động.

## Verdict

**Accept.** Blocking: 0 · Important: 1 (older defect, not introduced here) · Informational: 2.

| # | Result | Claude's own check |
|---|---|---|
| K1 backup | Pass | Read the script. Dry run then real run on `data/`: snapshot `app-20261011-134931.db` (9,273,344 bytes) in `~/Documents/Book Keeper Backups` (folder 700, file 600); `integrity_check` ok; books 3, messages 4, annotations 0 and `user_version` 10 equal the source; numbered backups 001–007 removed, 008–010 and `app.db.bak-before-chapter-fix-20261008*` kept |
| K2 split | Pass | Backend suite **125 passed** here (117 earlier tests plus 8 new). No file under `backend/tests` changed. Public names of `app.api`, `app.providers`, `app.chat`: none missing against `eb68674`. OpenAPI document hash equal (`07738a46…`), 35 routes equal in order |
| K3 README | Pass | Heading order as specified; every number and link of the old file is present; one `[Đo]` label before and after |
| K4 screenshots | Pass | Plain full browser run: `plans/` unchanged. Run with `BRAND_SCREENSHOTS=1`: files written (3 differ in content, the views that show the chapter edge) |
| K5 chapter edge | Pass | One-line style change; brand test asserts the new token and passes |
| K6 gates | Pass | Typecheck exit 0. Browser suite outside the sandbox: **8 passed, 1 skipped, no retries**. Build not re-run by Claude (local hook refuses the command); the emitted files are newer than every source file |

## Findings

### Important (existing defect, exposed by this run)

1. **A book-branch cost estimate can claim "cached" for a document never sent.**
   `book_cost_estimate` tests `self._book_cache_seen.get(key, 0) > time.monotonic() - 3600`. While the
   machine's monotonic clock is below 3600 seconds, an unseen key compares as cached, so the estimate
   shown before the first whole-book question uses the cache-read price. The ledger is unaffected; only
   the estimate is too low, and only in the first hour after boot. Codex saw the existing test
   `test_book_cache_estimate_waits_for_reported_cache_tokens` fail for this reason on the untouched
   baseline; it passes here because this machine's clock is past an hour. Fix assigned to
   `plans/eval-breadth` stage 1.

### Informational

1. One existing chat test loads the real embedding model and fails when the model cache is empty and
   the network is closed. It passes on this machine. Injecting the fake embedder would make it hermetic.
2. `provider_core.py` is 496 lines, at the limit set for the split. Acceptable; the provider class is
   one cohesive unit.

## Not verified

- A restore from the snapshot was not rehearsed.
- The frontend build exit code is Codex's report.
