# Phase 0: Tích hợp logo mới

Status: done 2026-11-10 · commit `6c9401a` · brand-theme 1 passed (một cập nhật test có chủ đích, xem Task 0.2) · gate: typecheck 0, pytest 316 passed, e2e 60 passed / 1 skipped / 1 failed (ngoại lệ test 1200 trang), WebKit smoke passed · Effort: 30 phút

## Mục tiêu

Logo "sách mở + tia sáng" (phương án A) thay logo chữ K ở thư viện, đầu khung làm việc, favicon và biểu tượng Mac.

## Trạng thái hiện tại (đọc trước khi làm)

Fable đã làm các việc sau, chưa chạy test:

- Ba phương án nằm ở `plans/visual-refresh/logo-options/` (`option-a-book-spark.svg`, `option-b-monogram-b.svg`,
  `option-c-monogram-bs.svg`), bảng so sánh ở `logo-options/sheet.png`.
- `frontend/src/assets/brand/book-keeper-badge.svg` → `book-study-badge.svg` (nội dung = phương án A);
  `book-keeper-mark.svg` → `book-study-mark.svg` (favicon tròn, vẽ mới).
- Đã đổi tham chiếu trong `frontend/index.html`, `Library.tsx`, `Workspace.tsx` (biến `bookStudyBadge`),
  `frontend/tests/brand-theme.spec.ts` (regex `book-study-badge-`), `scripts/generate-mac-icon.sh`.
- Đã thêm cuối `frontend/src/styles.css` khối "Brand: the badge settles…" (hiệu ứng vào 520 ms, tắt khi Reduce Motion).
- Đã tạo lại `macos/AppIcon.icns`.

## Failure Protocol
Nếu một bước Verify không đạt điều kiện ghi sẵn: DỪNG phase. Không tự đoán cách sửa, không thử lại mù, không nới
điều kiện. Gọi subagent `kongming` với: phase và task, việc đã làm, lệnh và toàn bộ đầu ra, điều kiện không đạt. Làm
theo lời khuyên rồi chạy lại Verify. Nếu không gọi được `kongming`: DỪNG và báo người dùng đúng các bằng chứng đó.
Một test mới mà xanh ngay trước khi sửa mã cũng là Verify không đạt (test không kiểm đúng thay đổi), trừ khi task ghi
rõ đó là test chống hồi quy.

---

### Task 0.1 — Nếu người dùng chọn phương án khác A

Chỉ làm khi người dùng nói rõ chọn B hoặc C: `cp plans/visual-refresh/logo-options/option-b-monogram-b.svg frontend/src/assets/brand/book-study-badge.svg`
(hoặc `option-c-monogram-bs.svg`), rồi `zsh scripts/generate-mac-icon.sh`. Không sửa gì khác.

### Task 0.2 — Kiểm

- Cập nhật test có chủ đích (2026-11-10, sau tham vấn subagent kongming): assertion `badgeWidth` trong
  `brand-theme.spec.ts` giờ đo logo **sau khi** animation settle chạy xong (`await badge.getAnimations() … finished`).
  Trước đó nó lấy bounding rect giữa chuyển động (40.33 thay vì 44 vì transform). Điều kiện hợp đồng giữ nguyên:
  logo cục bộ, 44 px, tải được ở cả 4 ô ngôn ngữ × màu; không nới điều kiện.

- `grep -rn "book-keeper" frontend/src frontend/index.html frontend/tests scripts/generate-mac-icon.sh` — không in dòng nào.
- `npm --prefix frontend run typecheck` — thoát 0. `npm --prefix frontend run build` — có `built in`.
- `cd frontend && node_modules/.bin/playwright test tests/brand-theme.spec.ts --project=brand-theme` — không có `failed`.
- Chụp thư viện và khung đọc (script ở mục Gate bước 5), mở ảnh và xác nhận: logo hiện ở 44 px (thư viện) và 24 px
  (đầu khung làm việc), không vỡ hình, đọc được ở cả sáng và tối.

### Task 0.3 — Gate và commit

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

Commit: `feat: redraw the Book Study badge and favicon`.

Không chạy `scripts/install-mac-apps.sh` (thay app người dùng đang cài); báo người dùng tự chạy để thấy biểu tượng mới.
