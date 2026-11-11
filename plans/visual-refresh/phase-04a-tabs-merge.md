# Phase 4a: Gộp 6 tab còn 4

Status: done 2026-11-11 (e2e 72 passed, 1 ngưỡng 1200 trang đã biết; backend 316; WebKit smoke đạt) · Depends on: phase 3 · Effort: 4 giờ · Chỉ đổi cấu trúc, chưa làm đẹp

## Mục tiêu

Tab còn: **Trò chuyện · Chương · Ghi chú · Luyện tập**. Nội dung "Tổng quan" và "Thuật ngữ" không mất, chỉ đổi chỗ.

File được sửa: `StudyPanel.tsx`, `types.ts`, `useWorkspaceState.ts`, `Workspace.tsx` (nếu có `setTab("overview"|"terms")`),
`locale.ts`, `styles.css`, test.

## Thiết kế

| Trước | Sau |
|---|---|
| Tab "Tổng quan" (`value="overview"`, `StudyPanel.tsx` dòng ~276–308) | Khối đầu tiên của tab "Chương": `<details className="overview-block" open>` với `<summary>` "Tổng quan sách"; nội dung JSX giữ nguyên |
| Tab "Thuật ngữ" (`value="terms"`, dòng ~375–407) | Khối cuối của tab "Chương": `<details className="terms-block">` với `<summary>` "Thuật ngữ (N)"; nội dung JSX giữ nguyên, mặc định đóng |
| Tab "Cần luyện lại" | Tab "Luyện tập": chỉ đổi **chữ hiển thị**; `value="practice"` giữ nguyên |

- `StudyTab` trong `types.ts`: bỏ `"overview"` và `"terms"`.
- `useWorkspaceState.ts` dòng ~96: giá trị đã lưu `overview` hoặc `terms` → mở `"chapters"`.
- Tìm mọi `setTab("overview")`, `setTab("terms")`, `value === "overview"`…: đổi sang `"chapters"`; nếu chỗ đó cần cuộn tới
  khối tương ứng thì sau khi đổi tab gọi `document.querySelector(".overview-block" | ".terms-block")?.scrollIntoView()`
  và mở `details` (đặt `open = true`).
- CSS tab-list ở ≤ 480 px: lưới `repeat(4, 1fr)` một hàng thay cho 3 × 2. Kiểm ở 375 px: 4 tab vừa một hàng; nếu không
  vừa thì giữ `repeat(2, 1fr)` hai hàng và ghi lại.
- `locale.ts`: thêm `"Luyện tập": "Practice"`, `"Tổng quan sách": "Book overview"`, `"Thuật ngữ (": "Terms ("`.

## Failure Protocol
Nếu một bước Verify không đạt điều kiện ghi sẵn: DỪNG phase. Không tự đoán cách sửa, không thử lại mù, không nới
điều kiện. Gọi subagent `kongming` với: phase và task, việc đã làm, lệnh và toàn bộ đầu ra, điều kiện không đạt. Làm
theo lời khuyên rồi chạy lại Verify. Nếu không gọi được `kongming`: DỪNG và báo người dùng đúng các bằng chứng đó.
Một test mới mà xanh ngay trước khi sửa mã cũng là Verify không đạt (test không kiểm đúng thay đổi), trừ khi task ghi
rõ đó là test chống hồi quy.

---

### Task 4a.1 — Test trước

1. `getByRole("tablist", { name: "Nội dung học" })` có đúng 4 tab, tên theo thứ tự: Trò chuyện, Chương, Ghi chú, Luyện tập.
2. Trong tab Chương: `.overview-block` mở sẵn và chứa nội dung tổng quan của sách fixture (dùng một câu mà test cũ của
   tab Tổng quan đang kiểm); `.terms-block` đóng; bấm summary thì hiện danh sách thuật ngữ.
3. `localStorage` có `book-study:tab:<id>` = `overview` → tải lại → tab Chương được chọn.
4. 375 px: `.tab-list` có `scrollWidth ≤ clientWidth`.

### Task 4a.2 — Sửa mã theo Thiết kế

### Task 4a.3 — Sửa test cũ

`rg -n "Tổng quan|Thuật ngữ|Cần luyện lại|Overview|Terms|Needs practice|toHaveCount\(6\)" frontend/tests`.
- Bấm tab "Tổng quan" → bấm tab "Chương" (khối tổng quan đã mở sẵn).
- Bấm tab "Thuật ngữ" → bấm tab "Chương" rồi bấm summary "Thuật ngữ".
- Tab tên "Cần luyện lại" → "Luyện tập" (tiếng Anh: tên mới "Practice"). Tiêu đề `h2` bên trong tab ("Cần luyện lại")
  giữ nguyên chữ.
- Test `at phone width all six study tabs…` (ui-fixes) đổi thành 4 tab.
Liệt kê test đã sửa trong báo cáo. Không xoá assertion nào về nội dung; chỉ đổi đường đi tới nó.

Verify: 4 test mới pass; `book-flow`, `zz-accessibility`, `zz-keyboard`, `retrieval-practice` pass.

### Task 4a.4 — Gate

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

Commit: `refactor: fold Overview and Terms into the Chapters tab`.
