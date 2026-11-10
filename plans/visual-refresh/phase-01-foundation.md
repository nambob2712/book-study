# Phase 1: Nền tảng thị giác (token)

Status: done 2026-11-10 · commit `0772530` · gate: typecheck 0, pytest 316 passed, e2e 60 passed / 1 skipped / 1 failed (ngoại lệ 1200 trang), WebKit smoke passed · Effort: 3 giờ · Chỉ sửa `frontend/src/styles.css`

## Mục tiêu

Mọi cỡ chữ, độ đậm, bo góc, bóng trong `styles.css` lấy từ token. **Không đổi bố cục, không đổi HTML, không đổi
tên class.** Sau phase này app trông gọn hơn một chút nhưng mọi thứ vẫn ở chỗ cũ.

## Failure Protocol
Nếu một bước Verify không đạt điều kiện ghi sẵn: DỪNG phase. Không tự đoán cách sửa, không thử lại mù, không nới
điều kiện. Gọi subagent `kongming` với: phase và task, việc đã làm, lệnh và toàn bộ đầu ra, điều kiện không đạt. Làm
theo lời khuyên rồi chạy lại Verify. Nếu không gọi được `kongming`: DỪNG và báo người dùng đúng các bằng chứng đó.
Một test mới mà xanh ngay trước khi sửa mã cũng là Verify không đạt (test không kiểm đúng thay đổi), trừ khi task ghi
rõ đó là test chống hồi quy.

---

### Task 1.1 — Thêm token

Trong khối `:root { … }` đầu file (khối sáng, có `--app-canvas: #FBFAF4`), thêm ngay trước dấu `}` đóng:

```css
  --text-xs: .75rem;      /* 12px: nhãn phụ, chú thích */
  --text-sm: .8125rem;    /* 13px: chữ phụ */
  --text-body: .9375rem;  /* 15px: chữ giao diện */
  --text-prose: 1rem;     /* 16px: câu trả lời, nội dung chương */
  --text-title: 1.125rem; /* 18px: tiêu đề mục */
  --text-brand: 1.75rem;  /* 28px: tên app */
  --weight-regular: 400;
  --weight-medium: 500;
  --weight-strong: 600;
  --radius-control: 6px;
  --radius-card: 10px;
  --shadow-raised: 0 1px 2px color-mix(in srgb, var(--app-ink) 10%, transparent);
  --shadow-overlay: 0 12px 32px color-mix(in srgb, var(--app-ink) 22%, transparent);
  --app-divider: color-mix(in srgb, var(--app-border) 55%, transparent);
```

Verify: `grep -c -- "--text-body\|--radius-card\|--app-divider" frontend/src/styles.css` in ra `3` trở lên.

### Task 1.2 — Thay cỡ chữ theo bảng

Thay **mọi** `font-size` trong file (trừ khối token) theo bảng. Dùng tìm-thay toàn file cho từng giá trị.

| Giá trị hiện có | Thay bằng |
|---|---|
| `.63rem`, `.67rem`, `.7rem`, `.73rem`, `.75rem`, `.77rem` | `var(--text-xs)` |
| `.78rem`, `.79rem`, `.8rem`, `.81rem`, `.82rem`, `.83rem`, `.84rem`, `.85rem`, `.86rem` | `var(--text-sm)` |
| `.87rem`, `.875rem`, `.88rem`, `.9rem`, `.92rem`, `.95rem`, `.97rem`, `.98rem`, `1rem`, `15.5px` | `var(--text-body)` |
| `16px` | `var(--text-prose)` |
| `1.04rem`, `1.05rem`, `1.12rem`, `1.15rem`, `1.22rem`, `1.3rem` | `var(--text-title)` |
| `2rem` | `var(--text-brand)` |
| `.9em` | giữ nguyên (cỡ tương đối cho mã trong câu) |

Ngoại lệ: `html { font-size: 16px; }` giữ nguyên `16px` (đó là gốc của rem).

Verify: `grep -o "font-size: [^;]*" frontend/src/styles.css | sort -u` chỉ còn: 6 dòng `var(--text-…)`, `.9em`, và `16px`
(một lần, của `html`).

### Task 1.3 — Độ đậm

Thay toàn file: `font-weight: 550` → `var(--weight-medium)`; `font-weight: 600` và `font-weight: 650` →
`var(--weight-strong)`; `font-weight: 400` → `var(--weight-regular)`. `font-weight: 700` chỉ giữ ở `.library-brand`;
các chỗ 700 khác → `var(--weight-strong)`.

Verify: `grep -o "font-weight: [^;]*" frontend/src/styles.css | sort -u` chỉ còn 3 dòng `var(--weight-…)` và một `700`.

### Task 1.4 — Bo góc và bóng

- `border-radius: 2px`, `3px`, `4px`, `5px` → `var(--radius-control)`; `999px` giữ nguyên.
- `.dialog-content`, `.toast-root`, `.annotation-popover` (và mọi quy tắc có `box-shadow`): bo góc `var(--radius-card)`,
  `box-shadow: var(--shadow-overlay)`.
- `.button-primary`, `.button-secondary`: thêm `box-shadow: var(--shadow-raised)`.

Verify: `grep -o "border-radius: [^;]*" frontend/src/styles.css | sort -u` chỉ còn `var(--radius-control)`,
`var(--radius-card)`, `999px` (và `50%` nếu có sẵn).

### Task 1.5 — Đường kẻ nhạt hơn

Chỉ với các quy tắc dùng `border-bottom`, `border-top`, `border-left`, `border-right` **làm đường phân cách giữa các
vùng** (header, toolbar, hàng danh sách, tab-list, dialog-heading, dialog-actions): đổi `var(--app-border)` →
`var(--app-divider)`. **Không** đổi: viền của `input`, `textarea`, `select` (đang là `--app-muted`), viền nút
`.button-secondary`, viền thẻ trích dẫn, và khối `@media (prefers-contrast: more)`.

Trong khối `@media (prefers-contrast: more)` thêm `--app-divider: var(--app-muted);` cạnh dòng `--app-border` có sẵn.

Verify: test `text fields and the page field have an edge of at least 3 to 1…` và `reduced motion removes the highlight flash, and more contrast strengthens the dividers`
trong `frontend/tests/ui-fixes.spec.ts` vẫn pass (chạy sau khi build).

### Task 1.6 — Đo lại hai chỗ nhạy cảm

Chữ giao diện giảm từ 15.5 xuống 15 px nên phải đo lại:

- Test `chat answers and chapter text are 16 px with 60 to 75 characters per line` vẫn pass.
- Thanh công cụ ở 375 px: test `at phone width the PDF page starts higher…` (ui-declutter) và
  `reading mode keeps a way back to the library…` (ui-fixes) vẫn pass.

### Task 1.7 — Gate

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

Commit: `style: move type, weight, radius and shadow to design tokens`.
