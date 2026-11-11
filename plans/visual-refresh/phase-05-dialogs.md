# Phase 5: Hộp thoại và trạng thái

Status: done 2026-11-11 (e2e 96 passed, 1 ngưỡng 1200 trang đã biết; backend 316; WebKit smoke đạt) · Depends on: phase 4b · Effort: 4 giờ

## Mục tiêu

Cài đặt gọn còn hai nhóm lộ; tiền hiện 2 số lẻ; trạng thái tải, lỗi, toast cùng một kiểu; chế độ tối được rà lại.
Ảnh trước: [`evidence/before-08-settings.png`](evidence/before-08-settings.png).

File được sửa: `SettingsDialog.tsx`, `EditPagesDialog.tsx` (chỉ phần tiền và nhãn), `styles.css` (khối
`/* Visual refresh, phase 5 */`), `locale.ts`, test.

## Failure Protocol
Nếu một bước Verify không đạt điều kiện ghi sẵn: DỪNG phase. Không tự đoán cách sửa, không thử lại mù, không nới
điều kiện. Gọi subagent `kongming` với: phase và task, việc đã làm, lệnh và toàn bộ đầu ra, điều kiện không đạt. Làm
theo lời khuyên rồi chạy lại Verify. Nếu không gọi được `kongming`: DỪNG và báo người dùng đúng các bằng chứng đó.
Một test mới mà xanh ngay trước khi sửa mã cũng là Verify không đạt (test không kiểm đúng thay đổi), trừ khi task ghi
rõ đó là test chống hồi quy.

---

### Task 5.1 — Cài đặt

| Phần | Thay đổi | Kiểm |
|---|---|---|
| Ngôn ngữ | Giữ; lưu ngay khi đổi (đang như vậy thì giữ nguyên) | đổi sang English → giao diện đổi, không cần nút lưu |
| Model mặc định | Hai `select` lưu ngay khi đổi (gọi đúng hàm mà nút "Lưu mặc định" đang gọi); **bỏ nút "Lưu mặc định"**; toast "Đã lưu cài đặt." như hiện có | không còn nút "Lưu mặc định"; đổi model → `GET /api/settings` trả giá trị mới |
| Cảnh báo thiếu key | Kiểu cảnh báo: nền `--app-highlight`, icon tam giác SVG, `role="status"`; không viền kiểu ô nhập | phần tử có `role="status"` và computed nền = `--app-highlight` |
| "Xử lý lại sách đang mở", "Ngân sách API" | Chuyển vào `details.settings-advanced` có sẵn, đặt **trên** các mục nâng cao hiện có | hai tiêu đề đó không hiển thị cho tới khi mở "Nâng cao" |
| Tiền | Mọi số tiền trong `SettingsDialog.tsx` và bước xác nhận của `EditPagesDialog.tsx` dùng `formatCost` (`frontend/src/locale.ts`); bỏ số token ở bước xác nhận của `EditPagesDialog` như đã làm ở hộp thêm sách | hộp thoại không chứa chuỗi khớp `/\$\d+[,.]\d{4}/`; không chứa "token" |

Lưu ý: câu ngân sách có định dạng mà test `ngân sách gần giới hạn vẫn hiện các số nhất quán` (book-flow) kiểm. Đọc test đó
trước; nếu nó kiểm 4 số lẻ thì sửa test theo định dạng 2 số lẻ và ghi vào báo cáo; ba con số (đã dùng, giới hạn, còn
lại) vẫn phải nhất quán với nhau sau khi làm tròn.

Test trước (5): mỗi dòng "Kiểm" một test. Sửa test cũ nào bấm "Lưu mặc định" (`rg -n "Lưu mặc định|Save defaults" frontend/tests`)
thành: đổi `select` rồi chờ toast.

### Task 5.2 — Trạng thái thống nhất

- **Tải:** `.loading-line`, `.workspace-loading`, `.library-loading`, `.practice-empty[role=status]` khi đang tải: thêm một
  thanh khung xương (`.skeleton`: cao 12 px, nền `--app-surface-alt`, hiệu ứng mờ dần 1.2 s, tắt khi Reduce Motion) phía
  trên dòng chữ; **giữ nguyên chữ** (test và trình đọc màn hình dùng).
- **Lỗi và cảnh báo:** `.notice-error` nền pha 6% `--app-danger`, viền trái 3 px `--app-danger`, icon; `.notice-warning`
  nền `--app-highlight`, viền trái `--app-highlight-strong`. Bỏ viền bốn cạnh.
- **Toast:** bo `--radius-card`, bóng `--shadow-overlay`, nền `--app-ink`, chữ `--app-surface` (kiểm tương phản ≥ 4.5:1).
- **Hộp thoại:** `.dialog-content` bo `--radius-card`; `.dialog-heading` và `.dialog-actions` dùng `--app-divider`; lớp phủ
  `.dialog-overlay` mờ 45% `--app-ink`.

Test (2): toast có tương phản ≥ 4.5:1 ở sáng và tối; với `reducedMotion: "reduce"`, `.skeleton` có `animation-name: none`.

### Task 5.2b — Điểm từ bản soát unslop (2026-11-11): thư viện và menu

| Phần | Thay đổi | Kiểm |
|---|---|---|
| Logo thư viện (`styles.css`, `.library-brand img`) | Bỏ bóng đổ pha màu accent và hiệu ứng `brand-settle`; hình logo giữ nguyên (người dùng duyệt 2026-11-11) | computed `animation-name` = `none`, `filter` = `none` |
| Nút "+ Thêm sách" | Ký tự `+` thành icon SVG dấu cộng 16 px, nét 1.5, `aria-hidden`; tên truy cập giữ "Thêm sách" hoặc tên hiện có | tên nút không đổi; nút chứa `svg` |
| Nút "⋯" trên thẻ sách | Canh theo dòng tên sách (`align-self: flex-start`) | đỉnh nút cách đỉnh tên sách ≤ 4 px |
| Đệm lệch lưới 4 px | `.book-card` 14 px → 16 px; `.book-menu-item` `.55rem .7rem` → `8px 12px` | computed padding là bội số của 4 |
| Dấu chọn model "✓" | Icon SVG dấu tích 16 px, màu accent | menuitemradio đang chọn chứa `svg` |
| CSS chết `.model-menu` | Xoá (component đã xoá ở phase 3) | `rg "model-menu" frontend/src` không còn kết quả |

Giữ font hệ thống (người dùng chọn 2026-11-11); không thêm font có chân.

### Task 5.3 — Rà chế độ tối

Chạy `reader-audit.mjs` (đã chụp sáng và tối). Mở từng ảnh tối và kiểm: không có khối nền trắng ngoài trang PDF, không
chữ nào chìm vào nền, bóng không tạo viền sáng. Lỗi nào thấy thì sửa bằng token trong khối `prefers-color-scheme: dark`,
không thêm màu mới. Ghi danh sách chỗ đã sửa vào báo cáo.

### Task 5.4 — Gate cuối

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

Commit: `feat: simplify Settings and unify loading, error and toast styles`.

Sau commit: thêm vào `plans/book-study-mvp/decisions.md` một dòng cho mỗi phase (quyết định, lý do, cách hoàn tác), và
ghi mục "Kết quả" cuối `plans/visual-refresh/plan.md`: số test, ảnh trước/sau của 6 màn hình, việc chưa làm.
