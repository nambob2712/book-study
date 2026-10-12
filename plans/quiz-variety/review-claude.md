# Review: quiz-variety (Claude)

Reviewer: Claude · 2026-10-12 · Real comparison run in the main checkout after the merge.

> Tóm tắt (VI): Chấp nhận. Tạo lại câu hỏi thật trên sáu chương: số cặp câu hỏi dựa vào cùng một đoạn
> giảm từ 4 xuống 0, chi phí không đổi.

## Measured (real `claude-sonnet-5-5` generation, `claude-haiku-5-5` support check)

Six *Think Python* chapters (1, 3, 11 in Vietnamese; 7, 16, 18 in English), isolated evaluation
database, same script as the earlier run.

| | Before (2026-10-11) | After (2026-10-12) |
|---|---:|---:|
| Kept / dropped | 15 / 3 | 15 / 3 |
| Pairs of questions in one chapter citing overlapping passages | 4 of 13 | **0 of 12** |
| Pairs citing the same page | 6 | 1 |
| Ledger cost | USD 0.442528 | USD 0.444441 |

Claude read the 15 new questions: within each chapter they ask about different ideas (for example
chapter 3: what a function definition is for, why `print(cat)` outside `cat_twice` raises `NameError`,
and what happens to an unassigned `math.sqrt(5)` in a script).

## Findings

- **Informational: the estimate shown before generation is now about three times the cost.** It covers
  the possible retries: USD 0.21–0.27 estimated per chapter against USD 0.05–0.09 spent. It is an upper
  bound and the interface text says so, but a learner may be put off by it. Showing a typical figure
  beside the upper bound would be more useful.
- **Limit:** one book, six chapters, one run. Distinct passages do not prove distinct ideas; that part
  rests on one reading.
