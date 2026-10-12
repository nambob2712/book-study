# Plan: quiz-cost

Status: COMPLETE_WITH_CONCERNS · 2026-10-12 · Author: Claude · Implementer: Codex

> Tóm tắt (VI): Mỗi lần tạo "Kiểm tra mức hiểu", nội dung cả chương được gửi cho model ba lần (tối đa năm
> lần nếu phải thử lại) với giá đầy đủ. Dùng bộ nhớ đệm của nhà cung cấp để các lần sau chỉ trả giá đọc
> cache, và hiện ước tính sát thực tế hơn.

## Facts

- `generate_quiz` in `backend/app/quiz.py` sends the chapter document with each generation call, built
  with `book_document(pages, cache=False)`.
- Measured on 2026-10-12, six *Think Python* chapters: USD 0.444441 in total, USD 0.05–0.09 per chapter.
- The estimate shown before generation covers every possible retry and was USD 0.21–0.27 per chapter,
  about three times what was spent.
- The book-branch chat already uses a one-hour cache on the whole-book document, and the provider code
  already prices cache writes and cache reads.

## Changes

1. Mark the chapter document for the provider's short-lived prompt cache in every generation call of
   one comprehension check, so the first call writes the cache and later calls in the same generation
   read it. Citations must keep working; keep the document bytes identical across the calls so the
   cache is hit. If the chapter is below the provider's minimum cacheable size, behave as today.
2. Price it correctly everywhere: the admitted spend bound stays a true upper bound (assume a cache
   write and no hits); the ledger records cache-write and cache-read tokens as the provider reports them.
3. Show two figures before generation: a **typical** cost (three calls, one cache write, two reads, no
   retry, the support checks) and the **upper bound** already computed. Both languages. Apply the same
   two-figure display to the deconstruct estimate only if its bound is also far above its usual cost;
   say what you found.
4. Leave question content, levels, overlap handling, support check and grading untouched.

## Constraints

- No real model call here (no `backend/.env`). Fake-provider tests only; Claude measures the real cost
  in the main checkout afterwards with `scripts/regenerate_eval_quiz.py`.
- Existing tests pass. A test that encodes the old uncached request or the single estimate figure may
  change; list each edit in the evidence with the old and new assertion.

## Acceptance

| # | Evidence |
|---|---|
| C1 | Tests: every generation call of one check carries the cache marker on an identical document; a chapter below the minimum size is sent as today |
| C2 | Tests: bound assumes no cache hit; ledger rows carry reported cache-write and cache-read tokens and their cost |
| C3 | Tests and a screenshot-free description: the estimate response has typical and upper figures; the interface shows both in Vietnamese and English |
| C4 | Arithmetic, labelled as an estimate: expected cost for a 9,000-token chapter before and after, from the configured prices |
| C5 | Backend suite, typecheck and build pass; counts stated |
