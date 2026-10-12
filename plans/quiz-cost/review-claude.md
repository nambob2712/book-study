# Review: quiz-cost (Claude)

2026-10-12 · Reviewer: Claude · Reviewed: uncommitted working tree on `lane/k-quiz-cost`

> Tóm tắt (VI): Mã cache và cách tính trần chi phí đúng. Nhưng bài test trình duyệt mới thất bại: với
> provider giả lập, API trả "trần dự phòng" bằng 0 trong khi "chi phí thường gặp" lớn hơn 0. Trả lại
> Codex sửa cho hai con số nhất quán. Chi phí thật sẽ đo sau khi gộp vào `main`.

## Verdict

`CHANGES_REQUESTED` — one finding. The rest is accepted, pending the real-cost measurement.

## What I ran

`npm --prefix frontend run test:e2e` in this worktree, outside the sandbox, 2026-10-12:
**8 passed, 1 failed, 4 did not run.**

```
[book-flow] › tests/book-flow.spec.ts:607:1 › kiểm tra mức hiểu chỉ tạo sau xác nhận, lưu bài làm và giữ bộ câu hỏi
  Error: expect(received).toBeGreaterThanOrEqual(expected)
  Expected: >= 0.0242717
  Received:    0
  > 643 | expect(estimateResponse.reservation_bound_usd).toBeGreaterThanOrEqual(estimateResponse.estimated_cost_usd);
```

## Finding 1. The two figures disagree under the fake provider (blocking)

`LLMProvider.reservation_bound` returns `0` for a model whose provider is `fake`, while the new typical
figure in `generation_estimate` is computed with `calculate_cost(provider.models[SONNET], …)`, which
prices the same model from its listed prices. The estimate endpoint therefore returns
`reservation_bound_usd: 0` with `estimated_cost_usd: 0.0242717` in the browser test server, the new
assertion fails, and the confirmation panel shows a bound below the typical cost.

Required: in every provider mode the endpoint returns `reservation_bound_usd >= estimated_cost_usd`.
Under the fake provider the two figures follow one rule (the deconstruct estimate is the reference:
check what it returns there and match it). Do not weaken the browser assertion; make it pass. Add a
backend test for the fake-provider case.

## Accepted (read, not re-run)

- The system prompt is identical for the three levels and the document is the first user block, so the
  cached prefix is the same across the calls of one check.
- The provider modules are unchanged. The bound already prices every input token at the higher of the
  input and cache-write price, so it stays an upper bound with a cache write.
- Eligibility counts only the prefix up to the breakpoint; a failed count disables caching only.

## Open, for Claude after the merge

Real cache hits and real cost are unmeasured. I will regenerate the six evaluation chapters in the main
checkout under the spend guard and compare with USD 0.444441. The 512-token minimum is unverified; a
wrong value cannot break a request (the provider ignores a marker below its minimum), it would only
make the typical figure too low for very short chapters.

---

# Round 2 (2026-10-12, after the repair)

Verdict: `ACCEPTED` for merge. Real cost remains unmeasured until the merge.

| Check, run by Claude outside the sandbox | Result |
|---|---|
| `npm --prefix frontend run build`, then `npm --prefix frontend run test:e2e` | 12 passed, 1 skipped (the same skip as on `main`) |
| `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` | 297 passed |
| `git diff --check` | clean |

Finding 1 is closed: under the fake provider both figures are zero, and the browser assertion
`reservation_bound_usd >= estimated_cost_usd` passes unweakened. One existing assertion changed with it:
`test_deconstruct.py` no longer requires a positive fake-provider estimate and requires both figures
to be zero instead. I accept that change; a priced estimate for a provider that spends nothing was the
inconsistency.

---

# Real measurement (Claude, 2026-10-12, after the merge into `main`)

> Tóm tắt (VI): Đo bằng model thật trên sáu chương: chi phí giảm từ USD 0,4444 xuống USD 0,2336 (47%).
> Cache hoạt động ở cả sáu chương. Một chương tiếng Việt mất cả ba câu ở lần đo này; khi tạo lại và xem
> lý do thì không thấy liên quan tới cache.

Command, isolated data directory, spend cap in force:

```
DATA_DIR=./data/real-verification MAX_SPEND_USD=17.60 PYTHONPATH=backend .venv/bin/python scripts/regenerate_eval_quiz.py --output data/real-verification/eval-runs/quiz-cost-20261012-generations.json
```

| Chapter, language | Kept / dropped | Typical estimate shown (USD) | Actual cost (USD) | Same chapter before the cache (USD) |
|---|---|---:|---:|---:|
| 1, vi | 3 / 0 | 0.0499 | 0.0362 | 0.0682 |
| 3, vi | 3 / 0 | 0.0565 | 0.0446 | 0.0824 |
| 11, vi | 0 / 3 | 0.0606 | 0.0504 | 0.0951 |
| 7, en | 2 / 1 | 0.0474 | 0.0301 | 0.0593 |
| 16, en | 3 / 0 | 0.0440 | 0.0277 | 0.0520 |
| 18, en | 3 / 0 | 0.0600 | 0.0446 | 0.0874 |
| **Total** | **14 / 4** | **0.3184** | **0.233569** | **0.444441** |

- Ledger: 6.520301 → 6.753871, 36 calls. In every chapter the first generation call reports a cache
  write equal to the chapter prefix (for example 9,648 tokens) and the two later calls report the same
  number as cached input.
- The typical estimate is about 1.36 times the actual cost. The single figure shown before this change
  was about three times the actual cost.
- "Before" is the run of the same six chapters earlier the same day
  (`quiz-variety-20261012-generations.json`), which kept 15 of 18.

## The chapter that lost all three questions

Chapter 11 in Vietnamese kept 0 of 3 here; the two earlier runs kept 3 and 2. I regenerated it once
more with tracing (USD 0.0141, ledger 6.767995 afterwards): kept 1, dropped 2. Observed reasons:

- one answer drew on two cited passages; the support check receives one passage and judged the answer
  unsupported;
- one answer contained `<cite index=…>` tags written into the JSON text, with no citation returned by
  the provider, so there was nothing to verify.

Both are model behaviours that the existing rules drop on purpose. A cache hit does not change what
the model receives, and four runs of one chapter cannot show a difference between cached and uncached
generation. What the result does show is that a chapter can end with no question at all. A dropped
level is not retried today; with the cache a retry would cost about USD 0.005.

Not measured: other books, the 512-token minimum for caching (all six chapters are far above it), and
cost when two retries for overlap are needed.
