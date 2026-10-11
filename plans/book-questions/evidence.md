# Book questions — implementation evidence

Date: 2026-10-11. Status: **BLOCKED at browser verification**. The implementation, offline
validation, backend suite, typecheck and build are complete. Chrome exited before Playwright could
open a page, so the required Vietnamese/English browser flow and visual highlight remain unobserved.
No real model call, private key or paid evaluation was used.

## Acceptance record

| Gate | Result | Evidence and limit |
|---|---|---|
| J1 · finder | **Verified offline** | `test_book_question_finder.py` covers numbered questions and keyed answers, missing answers, excluded pages, books without keys, malformed input, letter-spaced headings and indented/nested numbered items. Finder uses only stored selected-page text and cannot block ingest. |
| J2 · real books | **Verified offline** | The app parser and chapter detector found **208 pairs** in the private *Automate the Boring Stuff* PDF with its golden page selection; counts are below. The same path found **0 pairs** in *Think Python*. All **208/208** short answer excerpts occur in the physical answer page's PyMuPDF text layer. This checks text location, not browser highlight or semantic answer quality. |
| J3 · backend | **Verified offline in original lane** | The original lane's migration was numbered 012 and replayed over v11 data with a backup. Integration renamed it `013_book_questions.sql`; the integrated replay over v12 data and `app.db.bak-013` is recorded in [integration evidence](../integration/evidence.md). Tests cover lazy scan of existing books, stable IDs, page-selection staleness, grading through `quiz_grade` with ledger/spend cap, repeat/follow-up attempts, notes, practice queue, suppression and exactly three-day due time. The page-edit test covers a grading start during PDF parsing. |
| J4 · VI/EN browser | **Blocked before UI action** | `frontend/tests/book-questions.spec.ts` contains the fake-provider flow for both languages, question and answer page chips, reveal/highlight, note, second answer and history. Chrome exited `SIGABRT` at launch; no browser assertion or screenshot ran. A separate HTTP fake-provider smoke exercised upload, one pair, two `quiz_grade` calls, note and practice state; it did not verify the rendered UI. |
| J5 · gates | **Partial** | Full backend **166 passed**; TypeScript typecheck and Vite build passed; `git diff --check` passed. Full Playwright suite: **10 failed at browser launch, 1 skipped**; no UI assertions ran. Vite reported its large-chunk warning. |
| J6 · user note | **Done below and in README** | Usage, illustrative cost and recognized/unrecognized formats are stated in Vietnamese. |

## Real-book finder counts

Both files were parsed in place, offline, with the app's `parse_pdf` and `detect_chapters` paths.
The private PDF and its text were not copied into this worktree or any tracked artifact. The ATBS
selection came from `eval/golden-atbs-pages.json` in the main checkout (505 physical pages, 453
included). Think Python used the parser's suggested selection (244 physical pages, 221 included).

| Chapter | Questions found | Answers found | Pairs kept |
|---:|---:|---:|---:|
| 1 | 10 | 10 | 10 |
| 2 | 14 | 14 | 14 |
| 3 | 14 | 14 | 14 |
| 4 | 17 | 16 | 16 |
| 5 | 8 | 8 | 8 |
| 6 | 10 | 10 | 10 |
| 7 | 22 | 22 | 22 |
| 8 | 9 | 9 | 9 |
| 9 | 4 | 4 | 4 |
| 10 | 12 | 12 | 12 |
| 11 | 18 | 17 | 17 |
| 12 | 19 | 19 | 19 |
| 13 | 14 | 14 | 14 |
| 14 | 7 | 7 | 7 |
| 15 | 8 | 9 | 8 |
| 16 | 7 | 7 | 7 |
| 17 | 9 | 9 | 9 |
| 18 | 9 | 8 | 8 |
| **Total** | **211** | **209** | **208** |

Think Python: **0 questions under the supported headings, 0 keyed answers, 0 pairs offered**.

## Commands and measured results

```text
FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests
  166 passed, 62 dependency/deprecation warnings in 7.63s

npm --prefix frontend run typecheck
  passed
npm --prefix frontend run build
  passed; Vite emitted a large-chunk warning

FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models npm --prefix frontend run test:e2e
  10 failed at Chrome launch (SIGABRT), 1 skipped; 0 UI assertions observed

git diff --check
  passed
```

The synthetic HTTP smoke used only `FakeProvider`: a three-page selected PDF yielded one pair,
two grading attempts produced two `quiz_grade` tasks and no generation task, the note endpoint
returned 201, and practice moved from weak to clear after a correct repeat. Browser ports 8766/8767
were free before the attempt; test servers were stopped afterward. No live visual inspection is
claimed. An independent code review found and checked fixes for the lazy-scan/page-edit race, a
grading/page-edit race, and numbered-list indentation ambiguity.

## Cách dùng và chi phí ước tính

Trong thẻ **Chương**, mở **Câu hỏi của sách** nếu chương có câu hỏi được ghép với đáp án. Bấm chip
trang để xem câu in trong PDF. Viết câu trả lời và chọn **Chấm câu trả lời**; lúc đó đáp án của sách
và chip tới trang đáp án mới hiện ra. Bạn có thể trả lời lại, lưu bài làm chưa đạt vào **Ghi chú** và
xem mục cần ôn ở **Cần luyện lại**. Kết quả chấm là nhận xét định tính; hãy tự đối chiếu với trang sách.

Bộ tìm kiếm nhận các câu đánh số dưới tiêu đề tiếng Anh `Practice Questions` hoặc `Review Questions`,
và đáp án đánh số, chia theo `Chapter N` trong mục đáp án tương ứng. Câu không đánh số, đáp án ở
website ngoài PDF, answer key thiếu tiêu đề/chia chương phù hợp hoặc PDF chỉ có ảnh có thể không
được nhận ra. Không có OCR hay lời gọi model để tạo câu. Đổi ngôn ngữ ứng dụng không đổi chữ in
trong sách; chỉ giao diện và phản hồi chấm theo ngôn ngữ đã chọn.

**Ước tính minh họa, chưa đo với API thật cho câu hỏi sách:** với 1.000 token đầu vào và 300 token
đầu ra, giá Haiku đang cấu hình là USD 0,10 và 0,50 mỗi triệu token; phép tính là
`(1.000 × 0,10 + 300 × 0,50) / 1.000.000 = USD 0,00025/lượt chấm`. Chi phí thật phụ thuộc token
usage và có thể tăng nếu cần sửa JSON lỗi; mọi lượt gọi được ghi vào ledger và chịu giới hạn chi tiêu.

## Remaining gate and merge note

Run `npm --prefix frontend run test:e2e` in an environment that can launch Chrome, inspect the
Vietnamese/English question flow and actual answer highlight, then update J4/J5 and the status.
Migration 012 was the next free number in the original lane. Integration placed deconstruct at 012
and renamed book questions to **013**. The original lane verification made no commit or push.
