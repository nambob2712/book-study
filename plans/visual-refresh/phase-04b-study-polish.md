# Phase 4b: Làm đẹp chat và thẻ chương

Status: done 2026-11-11 (e2e 82 passed, 1 ngưỡng 1200 trang đã biết; backend 316; WebKit smoke đạt) · Depends on: phase 4a · Effort: 5 giờ

## Mục tiêu

Chat đọc như một cuộc trò chuyện; thẻ chương có một hành động chính. Ảnh trước:
[`evidence/before-05-reader-chat-answer.png`](evidence/before-05-reader-chat-answer.png),
[`evidence/before-06-chapter.png`](evidence/before-06-chapter.png).

File được sửa: `ChatView.tsx`, `MarkdownAnswer.tsx` (chỉ phần render trích dẫn), `StudyPanel.tsx` (thẻ chương),
`styles.css` (khối `/* Visual refresh, phase 4b */`), `locale.ts`, test.

## Failure Protocol
Nếu một bước Verify không đạt điều kiện ghi sẵn: DỪNG phase. Không tự đoán cách sửa, không thử lại mù, không nới
điều kiện. Gọi subagent `kongming` với: phase và task, việc đã làm, lệnh và toàn bộ đầu ra, điều kiện không đạt. Làm
theo lời khuyên rồi chạy lại Verify. Nếu không gọi được `kongming`: DỪNG và báo người dùng đúng các bằng chứng đó.
Một test mới mà xanh ngay trước khi sửa mã cũng là Verify không đạt (test không kiểm đúng thay đổi), trừ khi task ghi
rõ đó là test chống hồi quy.

---

### Task 4b.1 — Chat

| Phần | Thay đổi | Kiểm |
|---|---|---|
| Tin của người dùng | Bong bóng lệch phải, nền `--app-accent-soft`, bo `--radius-card`, không viền, rộng tối đa 80% | `.message-user` có `margin-left: auto` (computed `justify-self`/`align-self` end) |
| Trả lời | Không viền, không đường kẻ ngăn giữa các tin; khoảng cách dọc 20 px | computed `border-top-width` và `border-bottom-width` của `.message-assistant` = `0px` |
| Trích dẫn đã xác minh | Chip như hiện nay (`PDF 2`), bo `--radius-control` | giữ tên truy cập và hành vi bấm |
| Trích dẫn **chưa xác minh** | Chip viền đứt màu `--app-danger`, chữ `PDF 4`, icon tam giác cảnh báo SVG 12 px; `title` và `sr-only` = "Chưa xác minh". Không còn chuỗi `[PDF 4 · Chưa xác minh]` in thẳng | văn bản hiển thị của câu trả lời không chứa `[PDF`; chip có `title` chứa "Chưa xác minh" |
| Gợi ý nhanh | Ba chip bo 999px, nền `--app-surface-alt`, không viền; giữ nguyên chữ, điều kiện disabled/ẩn | tên nút không đổi |
| "Suy nghĩ sâu" | Từ checkbox thành nút gạt nhỏ đặt trong hàng với nút Gửi; vẫn là `<input type="checkbox">` (ẩn hình, có nhãn) để test `getByLabel` không đổi | `getByLabel("Suy nghĩ sâu")` (hoặc tên hiện có trong test) vẫn check được |
| Dòng "Enter gửi · Shift+Enter…" | Chỉ hiện khi ô nhập đang focus (`.compose:focus-within .compose-hint`) | không focus: `display: none`; focus: hiện |

Trước khi sửa: đọc `ChatView.tsx` và `MarkdownAnswer.tsx`, ghi lại tên class thật của tin người dùng/trợ lý, chip trích
dẫn, và chuỗi chưa xác minh; dùng đúng tên đó (các tên trong bảng là mô tả, không phải tên bắt buộc).

Test trước (5): mỗi dòng "Kiểm" ở trên là một assertion; dùng sách fixture và câu hỏi "Chương này nói về điều gì?" như
test `chat answers and chapter text are 16 px…`. Câu trả lời của model giả luôn có một trích dẫn chưa xác minh.

### Task 4b.2 — Thẻ chương

| Phần | Thay đổi | Kiểm |
|---|---|---|
| Nền vàng cả thẻ (`.chapter-current`) | Bỏ nền; giữ vạch trái 3 px `--app-accent` và thêm nhãn nhỏ "Đang đọc" nền `--app-highlight` cạnh tên chương. Dòng "Bạn đang ở {chương}." ở đầu tab giữ nguyên | computed `background-color` của `.chapter-current` = màu `--app-surface`; nhãn "Đang đọc" hiện ở đúng một chương |
| "PDF 2–2 · Mục lục PDF" | Còn "Trang 2" hoặc "Trang 2–5" (bỏ nguồn mục lục; nếu `page_start === page_end` chỉ in một số) | thẻ không chứa "Mục lục PDF" |
| "Hoàn tất" | Ẩn khi chương đã xong; các trạng thái khác (đang xử lý, lỗi, thử lại) giữ nguyên | thẻ chương đã xong không chứa "Hoàn tất" |
| Ba nút hoạt động | "Kiểm tra mức hiểu" là `button-primary`; "Nhớ lại tự do" và "Mổ xẻ một ví dụ" là `button-subtle` cùng hàng (vẫn lộ, chỉ nhẹ hơn) | tên ba nút không đổi; đúng một `.button-primary` trong `.chapter-actions` |

Đây là thay đổi một quyết định thương hiệu cũ (nền vàng sữa cho chương hiện tại, `plans/brand-theme/plan.md`). Người
dùng đã duyệt hướng này trong plan visual-refresh; thêm một dòng vào `plans/book-study-mvp/decisions.md` ghi lại.

Test trước (4): mỗi dòng "Kiểm" một assertion. Sửa test brand-theme nếu nó kiểm nền vàng của `.chapter-current`:
đổi sang kiểm nhãn "Đang đọc" có nền `--app-highlight`.

### Task 4b.2b — Điểm từ bản soát unslop (2026-11-11)

Người dùng chọn gộp các điểm soát unslop vào phase gần nhất. Dấu riêng của app: màu vàng dạ quang chỉ đánh dấu
"bạn đang ở đâu trong sách" (dải tiến độ và nhãn "Đang đọc"), không dùng ở chỗ nào khác.

| Phần | Thay đổi | Kiểm |
|---|---|---|
| Tiêu đề phụ viết hoa giãn chữ ("TÓM TẮT", "ĐIỂM CHÍNH", "CHỦ ĐỀ"…; `.overview-section h3, .chapter-subheading`) | Chữ thường câu, không giãn chữ, màu muted, cỡ `--text-sm` | computed `text-transform` = `none` |
| Dòng "Bạn đang ở {chương}." tô vàng | Bỏ nền vàng (vàng chỉ còn ở nhãn "Đang đọc") | computed nền của `.chapter-location-hint` trong suốt |
| Tab đang chọn được đánh dấu hai lần (nền + gạch chân) | Chỉ gạch chân 2 px `--app-accent` và chữ accent; bỏ nền `--app-accent-soft` | computed nền của tab đang chọn trong suốt |
| Dòng meta của tin trả lời hiện tên model (`fake-a`) | Bỏ tên model khỏi dòng meta; giữ phạm vi (Chương 1). Tên model vẫn trong menu "⋯" | dòng meta không chứa `message.model_id` |

Test brand-theme: sửa kiểm nền vàng của `.chapter-current` và của `.chapter-location-hint` theo hai dòng trên.

### Task 4b.3 — Kiểm trợ năng

Tương phản: chữ trong bong bóng người dùng (ink trên accent-soft) và chip chưa xác minh (danger trên surface) ≥ 4.5:1 ở
sáng và tối — tính bằng công thức WCAG trong test, như test viền ô ở ui-fixes. `zz-accessibility.spec.ts` pass.

### Task 4b.4 — Gate

Chạy theo thứ tự, lệnh trình duyệt chạy ngoài sandbox (quy tắc 4 của plan):

1. `npm --prefix frontend run typecheck` — thoát 0.
2. `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — có `316 passed`, không có `failed`.
3. `npm --prefix frontend run test:e2e` — không có `failed` nào ngoài test `a 1200-page book prepares in under 15 seconds…`
   (đang chờ quyết định từ plan ui-fixes). Ghi lại số `passed`.
4. `python3 scripts/webkit-smoke.py` — dòng cuối `WebKit smoke passed`.
5. Chụp ảnh "sau": `node plans/ui-fixes/evidence/reader-audit.mjs "$PWD" "$TMPDIR/vr-after"`, copy các ảnh liên quan vào
   `plans/visual-refresh/evidence/` với tên `after-phase{N}-*.png`, và gửi người dùng xem.
6. `git add` đúng các file phase này sửa (không add `plans/presentation-videos/`, `video-github/`), rồi commit theo
   thông điệp ghi ở cuối phase. Không push.
7. Sửa dòng Status ở đầu file phase thành `done <ngày>` kèm số test, và cập nhật bảng Tiến độ trong `plan.md`.

Commit: `feat: restyle chat messages, citations and chapter cards`.
