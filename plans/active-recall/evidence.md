# Active recall — implementation evidence

Date: 2026-10-11. Status: **BLOCKED at browser verification**. The local implementation and
backend/build gates are complete; the required browser run and screenshots could not be observed in
this environment. All model behavior below was tested with a fake provider or an offline Anthropic
transport stub. No real key or paid model call was used.

## Acceptance record

| Gate | Result | Evidence and limit |
|---|---|---|
| A1 · v10 migration | **Verified offline** | `test_v10_upgrade_keeps_attempt_and_linked_note_and_writes_backup` starts at v10 with an initial attempt, its follow-up, and a note linked to each. After migration 011, IDs, parent link, note links and foreign keys remain valid; `app.db.bak-011` contains the v10 data and version. |
| A2 · backend behavior | **Verified offline** | Repeat attempts and separate follow-ups, stale page/language refusal, free-recall validation/persistence/ledger, queue groups, suppression/restore and injected-clock boundaries just below, at and above three days are covered in `backend/tests/test_retrieval_practice.py`. The Anthropic transport stub checks the structured JSON schema and one successful ledger row without network access. |
| A3 · VI/EN browser flow | **Blocked before UI action** | `frontend/tests/retrieval-practice.spec.ts` contains the fake-provider VI/EN flow for retry/history, an older attempt's follow-up, recall cue hiding/results/page chips, queue navigation, due timing, reminders and library count. Playwright discovered 1 test, but Chrome exited before a page opened; none of those browser assertions ran. |
| A4 · three views, light/dark | **Blocked** | The spec captures `quiz`, `recall` and `practice` in light and dark when runnable. No screenshots were generated or visually inspected here. |
| A5 · gates | **Partial** | Backend: **150 passed**, 56 dependency/deprecation warnings. Frontend: TypeScript typecheck passed; Vite production build passed with the existing large-chunk warning. `git diff --check` passed. Browser: **1 test failed at browser launch, 0 UI assertions run**. |
| A6 · user note | **Done below** | Usage, illustrative token-based cost and excluded features are stated in Vietnamese. |

### Commands and measured results

```text
PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests
  150 passed, 56 warnings in 119.28s

PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests/test_retrieval_practice.py backend/tests/test_quiz.py
  38 passed in 2.47s

npm --prefix frontend run typecheck
  passed
npm --prefix frontend run build
  passed; Vite reported large chunks

frontend/node_modules/.bin/playwright test --config frontend/playwright.config.ts --project=study-flows --list retrieval-practice.spec.ts
  1 test discovered

FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models node_modules/.bin/playwright test --project=study-flows retrieval-practice.spec.ts
  1 failed before page action: browserType.launch: Target page, context or browser has been closed; Chrome exited SIGABRT

git diff --check
  passed
```

The independent bundled Chromium launch also aborted with
`MachPortRendezvousServer... Permission denied (1100)` during macOS `bootstrap_check_in`.
The in-app browser was unavailable and Computer Use was not approved for Chrome or Safari, so a
manual UI run was also unavailable. The fake-provider server used for that attempt on port 8878
was stopped; no screenshot or live UI result is claimed. Shared ports 8766/8767 were left to their
other owners.

### Existing test change

Only `backend/tests/test_quiz.py` changed an existing one-attempt assertion. Previously it expected
a second `initial` grade to raise `ValueError("already graded")`, then expected grades
`[partly, correct]` and two grading calls. It now asserts the second `initial` is saved, the
follow-up identifies the first attempt as its parent, grades are `[partly, partly, correct]`, and
three grading calls occur. The assertion that the *same follow-up* cannot be graded twice remains.
`frontend/tests/test_server.py` only extends the fake-provider fixture and injected test clock; it
does not change an existing assertion.

## Cách dùng và chi phí ước tính

Trong thẻ **Chương**, mở **Kiểm tra mức hiểu** rồi chọn **Trả lời lại** để làm tiếp cùng câu hỏi mà
không tạo lại bộ câu hỏi. Mở **Nhớ lại tự do** để viết trước khi xem lại tóm tắt; sau khi đối chiếu,
bấm trang nguồn của từng ý để tự kiểm tra. Thẻ **Cần luyện lại** cho thấy mục chưa vững ngay và mục
đã vững đến hạn sau ba ngày theo giờ địa phương. Có thể tắt hoặc bật lại lời nhắc cho mục đã vững.

**Ước tính minh họa, chưa đo trên API thật:** với 1.000 token đầu vào và 300 token đầu ra cho một
lượt Haiku, giá đang cấu hình là USD 0,10 và 0,50 cho mỗi triệu token, phép tính là
`(1.000 × 0,10 + 300 × 0,50) / 1.000.000 = USD 0,00025/lượt`. Chi phí thực phụ thuộc token usage;
phản hồi JSON lỗi có thể cần thêm một lời gọi sửa và mỗi lời gọi đều được ghi vào ledger và tính
theo giới hạn chi tiêu. Tạo lại câu hỏi là một quy trình tính phí riêng.

Phạm vi này **không có** flashcard, xuất dữ liệu, thông báo, thuật toán lịch ôn hoặc khoảng cách ôn
tăng dần. Kết quả model là nhận xét định tính, chưa được kiểm chứng độ chính xác hay hiệu quả học.

## Implementation and remaining gate

- Migration 011 keeps existing quiz IDs and quiz-linked annotations while allowing repeated attempts.
- Backend adds chapter recall, a fixed local three-day practice queue, reminder state, API routes and
  a versioned prompt. The queue excludes stale questions that cannot be answered.
- Frontend adds retry/history, a recall draft that hides cues, practice navigation/count and VI/EN
  labels. A later follow-up remains linked to its own initial attempt, including when opened from
  older history; failed recall loading restores the chapter content.
- `CLAUDE.md`, `README.md`, the MVP plan and decisions record the limited three-day exception to the
  previous non-goal. No commit or push was made.

The browser gate still needs a runtime permitted to launch Chrome or Chromium. Run the Playwright
command above from `frontend/` with ports 8766/8767 free, inspect the six generated images under
`plans/active-recall/screenshots/`, and record actual VI/EN results before changing this status to
complete. Real-provider grading and learner outcomes remain unmeasured by this fake-provider run.
