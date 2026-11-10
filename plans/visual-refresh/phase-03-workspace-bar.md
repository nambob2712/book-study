# Phase 3: Một thanh cho khung làm việc

Status: done 2026-11-11 (68 e2e đạt, 1 ngưỡng 1200 trang đã biết; WebKit smoke đạt) · Depends on: phase 2 · Effort: 5 giờ

## Mục tiêu

Header và thanh công cụ gộp thành một thanh. Trang PDF đầu tiên bắt đầu ở y ≤ 110 px (hiện 174) ở 1440 × 900 khi không
bật chế độ đọc. Ảnh trước: [`evidence/before-05-reader-chat-answer.png`](evidence/before-05-reader-chat-answer.png).

File được sửa: `Workspace.tsx`, `PdfReader.tsx`, `ModelMenu.tsx` (chỉ nếu cần đổi nơi đặt), `styles.css` (khối
`/* Visual refresh, phase 3 */`), `locale.ts`, test.

## Thiết kế

```
[← Thư viện] [logo 24] Tên sách ▸ Tên chương        [‹] [ 12 ] / 300 [›]        [−] 100% [+] [Chế độ đọc] [⋯]
────────────────────────── dải tiến độ chương (giữ nguyên) ──────────────────────────
```

- Thanh này là `.reader-toolbar` hiện có trong `PdfReader.tsx`, chạy hết chiều ngang cửa sổ. `header.workspace-header`
  bị bỏ. Muốn vậy: chuyển JSX của toolbar + dải tiến độ ra một component `ReaderBar` (trong file `PdfReader.tsx` hoặc
  file mới `ReaderBar.tsx`) và render nó trong `Workspace.tsx` phía trên `.workspace-split`; truyền qua props các giá
  trị nó cần (page, actualCount, zoom, changeZoom, chapters, readingMode…). State zoom và draftPage chuyển lên
  `Workspace` hoặc hook `useWorkspaceState` — chọn một chỗ, không nhân đôi.
- Menu "⋯" (tên truy cập `Tùy chọn sách`) chứa đúng ba mục, giữ nguyên tên: "Chỉnh trang AI đọc", mục chọn model chat
  (tái dùng `ModelMenu`), "Cài đặt". Nút "Tiếp tục xử lý" (khi sách tạm dừng/lỗi) **không** vào menu: giữ lộ, kiểu nút phụ.
- Tên sách: `h1` giữ `ref={titleRef}`, `tabIndex={-1}`, `title`; cắt một dòng. Dòng phụ "N trang · Sẵn sàng" bỏ; chỉ
  hiện trạng thái + % khi sách **chưa** xử lý xong (cùng điều kiện đang dùng ở dòng phụ).
- Dòng `.reader-label` ("Trang in 3 (chưa chắc) · PDF 3") bỏ khỏi luồng; nội dung đó thành `title` của ô số trang và một
  `span.sr-only` cạnh ô. Test `the reader marks an uncertain printed page number in words next to that number` sửa để đọc
  `title` của `#reader-page-input` chứa "Trang in 1 (chưa chắc)".
- Icon: `‹ › − +` thay bằng SVG nội tuyến 16 px (`stroke="currentColor"`, `aria-hidden="true"`); nút giữ nguyên
  `aria-label` hiện có.
- Chế độ đọc: vẫn ẩn khung học và tay nắm chia; trên thanh ẩn tên sách, giữ "←" và tên chương. CSS `.reading-mode`
  hiện có sửa cho khớp cấu trúc mới.
- ≤ 760 px: thanh chỉ còn `← | ‹ ô ›  | − + | Đọc | ⋯` (ẩn logo, tên sách, tên chương, số %); hàng công tắc
  "PDF / Học cùng sách" giữ nguyên bên dưới.

## Failure Protocol
Nếu một bước Verify không đạt điều kiện ghi sẵn: DỪNG phase. Không tự đoán cách sửa, không thử lại mù, không nới
điều kiện. Gọi subagent `kongming` với: phase và task, việc đã làm, lệnh và toàn bộ đầu ra, điều kiện không đạt. Làm
theo lời khuyên rồi chạy lại Verify. Nếu không gọi được `kongming`: DỪNG và báo người dùng đúng các bằng chứng đó.
Một test mới mà xanh ngay trước khi sửa mã cũng là Verify không đạt (test không kiểm đúng thay đổi), trừ khi task ghi
rõ đó là test chống hồi quy.

---

### Task 3.1 — Test trước

1. 1440 × 900, không bật chế độ đọc: trang PDF đầu có `y ≤ 110`.
2. `header.workspace-header` không còn trong DOM; `getByRole("heading", { level: 1, name: <tên sách> })` vẫn có và
   vẫn nhận focus sau khi mở sách từ thư viện (test `a heading focused after navigation draws no focus ring` vẫn pass).
3. "Chỉnh trang AI đọc" và "Cài đặt" không hiển thị cho tới khi bấm nút `Tùy chọn sách`; sau khi bấm, bấm "Cài đặt"
   mở hộp thoại Cài đặt; đóng hộp thoại thì focus về nút `Tùy chọn sách`.
4. 375 × 812 (thường và chế độ đọc): `.reader-toolbar` có `scrollWidth ≤ clientWidth`; mọi nút trên thanh có
   `boundingBox` nằm trong 0…375 và cao, rộng ≥ 24.
5. 720 × 450, chế độ đọc: trang PDF đầu `y ≤ 80` (test có sẵn vẫn pass).

### Task 3.2 — Sửa mã theo mục Thiết kế

Làm theo thứ tự: (a) tách `ReaderBar`, app chạy y như cũ, chạy lại suite; (b) bỏ `workspace-header`, đưa nội dung vào
thanh và menu; (c) bỏ `.reader-label`; (d) icon; (e) CSS hẹp. Sau mỗi bước chạy `typecheck`.

### Task 3.3 — Sửa test cũ

`rg -n "Cài đặt|Chỉnh trang AI đọc|Settings|Edit AI pages|workspace-header|reader-label|model-trigger" frontend/tests`.
Mỗi chỗ bấm "Cài đặt" / "Chỉnh trang AI đọc" / nút model: thêm một bước bấm `Tùy chọn sách` trước. Viết một hàm trợ
giúp `openBookMenu(page)` trong từng file test cần dùng (không tạo file dùng chung mới nếu repo chưa có). Liệt kê test đã sửa.

Verify: 4 test mới pass; `zz-accessibility.spec.ts` và `zz-keyboard.spec.ts` pass.

### Task 3.4 — Gate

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

Commit: `feat: merge the workspace header and reader toolbar into one bar`.
