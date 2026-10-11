# Evidence: Mổ xẻ ví dụ

Status: **COMPLETE_WITH_CONCERNS** · 2026-10-11 · Worktree `c2-deconstruct` · Không commit hoặc push.

## Kết quả

Từ đoạn chọn trên trang PDF đã bao gồm hoặc từ tối đa ba gợi ý trong thẻ Chương, người học có thể xem ước tính và mức ngân sách giữ tạm, xác nhận tạo một phiên, trả lời từng bước, xem nhận xét và nguồn, trả lời lại, rồi mở lại phiên cùng danh sách khái niệm Nền tảng. Luồng mới lưu riêng với chat và quiz. Các bước không có dẫn nguồn hợp lệ hoặc không qua kiểm tra hỗ trợ bị loại; dưới hai bước thì không lưu phiên. Phiên cũ giữ lịch sử nhưng chặn trả lời khi ngôn ngữ hoặc tập trang đổi.

## Đối chiếu điều kiện chấp nhận

| Mục | Trạng thái | Bằng chứng |
|---|---|---|
| X1 | Đạt bằng test | `backend/tests/test_deconstruct_candidates.py`: khối mã, dòng shell, ví dụ đánh số có phép tính, không có ứng viên; mục lục đánh số không bị nhận nhầm. |
| X2 | Đạt bằng fake provider và HTTP test | 15 test Deconstruct/migration: thứ tự và loại bước, citation chỉ từ trang được bao gồm, Basis không trỏ đến trang sau ví dụ, kiểm tra hỗ trợ, số bước bị loại, dưới hai bước không lưu, ước tính/mức giữ tạm và từ chối trước cuộc gọi, đổi ngôn ngữ/trang, nhiều lần trả lời, trail, mở lại qua HTTP, migration `012` rồi `011`. Fake provider không phát sinh chi phí thực hoặc ledger row; đường gọi thật ghi usage trong `provider_anthropic.py` kể cả lỗi sau khi gửi yêu cầu. |
| X3 | **Chưa kiểm chứng trên trình duyệt** | `frontend/tests/deconstruct-flow.spec.ts` chứa luồng VI từ đoạn chọn và EN từ gợi ý, xác nhận ước tính, chấm/lặp, mở nguồn, highlight, trail và reload. Lượt chạy Chromium/Chrome và WebKit đều lỗi `browserType.launch` trước khi trang được tải. HTTP API smoke test đạt; không thay thế kiểm thử UI. |
| X4 | **Chưa có ảnh chụp** | Test được cấu hình tạo `step-light-vi.png`, `trail-light-vi.png`, `step-dark-en.png`, `trail-dark-en.png` trong `plans/deconstruct/screenshots/` khi chạy được trình duyệt. Thư mục chưa được tạo vì browser chưa khởi động. |
| X5 | Một phần | `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` → **157 passed, 56 warnings** (cảnh báo deprecation); `npm --prefix frontend run typecheck` → đạt; `npm --prefix frontend run build` → đạt (cảnh báo bundle >500 kB); `git diff --check` → đạt. Focused Playwright: **1 failed/1** trước UI trên Chrome, bundled Chromium và WebKit. Không chạy toàn bộ browser suite sau khi cả ba engine đều không khởi động. |
| X6 | Đạt | [README](../../README.md) hướng dẫn dùng tính năng, ước tính minh họa khoảng **USD 0,06–0,07** cho chương 5.000–10.000 token theo giá cấu hình và giới hạn đầu ra hiện tại, chưa gồm chấm bài; mức giữ tạm khác chi phí thực. Không có flashcard, xuất bài, lịch ôn. |

## Những gì đã thay đổi

- Backend: `backend/app/deconstruct*.py`, `backend/app/api_deconstruct.py`, migration `backend/migrations/012_deconstruct.sql`, bộ đếm migration rời `user_version`, và nhánh `complete_cited` ghi ledger với tên `deconstruct`.
- Frontend: thao tác chọn chữ ở `PdfReader`, điều hướng trong `App`/`StudyPanel`, `DeconstructView`, kiểu API, chuỗi VI/EN và kiểu dáng theo token hiện có. Tiêu đề bước nhận focus khi chuyển bước; kết quả chấm có thông báo cho trình đọc màn hình trong mã, chưa kiểm thử bằng trình đọc màn hình thật.
- Test: bộ test backend mới, fake responder và PDF fixture riêng cho Playwright, test luồng UI VI/EN.
- Tài liệu: README và [decisions.md](../book-study-mvp/decisions.md).

## Giới hạn và việc còn phải xác minh

1. Máy này chặn quá trình trình duyệt trước khi mở trang: Chrome 154 `SIGABRT` tại `RegisterApplication`, Chromium 1248 `mach_port_rendezvous ... Permission denied (1100)`/`SIGTRAP`, WebKit 2370 `Abort trap: 6`. CUA cũng không có quyền mở Chrome. Vì vậy chưa xác minh click flow, responsive, light/dark, highlight hoặc ảnh chụp. Các server thử nghiệm do lượt làm việc này mở đã dừng; cổng 8766/8767 trống sau khi kiểm tra.
2. Không có `backend/.env`; không có lời gọi Claude thật. Mức chi phí và chất lượng sinh/chấm chưa được đo. Citation của một lời đáp nhiều bước được đối chiếu theo đoạn trích đã xác minh và kiểm tra hỗ trợ, nhưng chưa chứng minh liên hệ ở mức text block riêng của Anthropic cho từng bước. Cần kiểm toán một phản hồi thật trước khi khẳng định mức đó.
3. Khe đua có sẵn ở API sửa tập trang: kiểm tra tác vụ đang chạy xảy ra trước một bước parse bất đồng bộ. Nếu sửa trang đã bắt đầu trước khi tạo phiên, phiên mới có thể bị từ chối lúc lưu sau khi đã dùng API. Bộ lưu chặn dữ liệu nguồn cũ; đường sửa trang thuộc ngoài phạm vi lần thay đổi này.

Khi chạy trên máy cho phép khởi động trình duyệt, kiểm tra cổng 8766/8767 trống, rồi từ `frontend/` chạy `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models npx playwright test tests/deconstruct-flow.spec.ts --project=study-flows`. Sau khi luồng đó đạt và bốn ảnh được xem, chạy `FASTEMBED_CACHE_PATH=/Users/nambob/Projects/portfolio/03-book-study-assistant/data/models npx playwright test` cho toàn bộ browser suite. Không coi các lệnh này là đã đạt trong bằng chứng hiện tại.
