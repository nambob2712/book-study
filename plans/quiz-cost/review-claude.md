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
