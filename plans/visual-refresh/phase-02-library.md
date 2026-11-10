# Phase 2: Thư viện

Status: done 2026-11-10 (full suite 65 passed, 1 failed = test 1200 trang đã biết; backend 316; WebKit smoke passed; thêm sửa `scripts/webkit-smoke.swift` .book-row → .book-card) · Depends on: phase 1 · Effort: 4 giờ

## Mục tiêu

Thư viện là lưới thẻ sách có ảnh bìa và thanh tiến độ; bấm thẻ để mở sách; "Xoá" nằm trong menu "⋯".
Ảnh trước: [`evidence/before-03-library.png`](evidence/before-03-library.png).

File được sửa: `frontend/src/components/Library.tsx`, file mới `frontend/src/components/BookCover.tsx`,
`frontend/src/styles.css` (một khối `/* Visual refresh, phase 2 */` ở cuối), `frontend/src/locale.ts`, các test nêu dưới.

## Failure Protocol
Nếu một bước Verify không đạt điều kiện ghi sẵn: DỪNG phase. Không tự đoán cách sửa, không thử lại mù, không nới
điều kiện. Gọi subagent `kongming` với: phase và task, việc đã làm, lệnh và toàn bộ đầu ra, điều kiện không đạt. Làm
theo lời khuyên rồi chạy lại Verify. Nếu không gọi được `kongming`: DỪNG và báo người dùng đúng các bằng chứng đó.
Một test mới mà xanh ngay trước khi sửa mã cũng là Verify không đạt (test không kiểm đúng thay đổi), trừ khi task ghi
rõ đó là test chống hồi quy.

---

### Task 2.1 — Viết test trước (thêm vào `frontend/tests/ui-fixes.spec.ts`, dùng lại `addBook`, `fixtureBytes`)

1. *Thẻ mở sách:* thêm sách, vào `/`, bấm vào tiêu đề sách trong `.book-card` → URL chứa `#/book/<id>`. Lặp lại: focus
   nút mở của thẻ rồi nhấn Enter → cũng mở.
2. *Bìa:* `.book-card .book-cover canvas` hiển thị trong 30 giây.
3. *Xoá trong menu:* trong thẻ không còn nút hiển thị tên bắt đầu bằng "Xoá"; bấm nút tên `Tùy chọn cho <tên sách>` → hiện
   mục `Xoá <tên sách> khỏi thư viện`; bấm → hiện hộp xác nhận "Xoá sách khỏi thư viện?" như hiện nay.
4. *Lưới:* ở 375, 768, 1440 px: `document.documentElement.scrollWidth <= innerWidth + 1`; số cột (đếm số `left` khác nhau
   của `.book-card`) lần lượt là 1, 2, ≥ 3 khi có ít nhất 3 sách.
5. *Tiến độ:* sách 300 trang với `last_page: 150` → `.book-card [role="progressbar"]` có `aria-valuenow="50"`, và thẻ
   vẫn chứa chữ "150/300" (cho trình đọc màn hình: class `sr-only` được phép).

Verify: cả 5 test fail vì chưa có `.book-card`.

### Task 2.2 — `BookCover.tsx`

- Component nhận `bookId`, `title`. Render `<Document file={"/api/books/" + encodeURIComponent(bookId) + "/pdf"} suspense={false}>`
  với `<Page pageNumber={1} width={120} renderTextLayer={false} renderAnnotationLayer={false} />` — cùng cách
  `EditPagesDialog.tsx` vẽ thumbnail (copy phần import `react-pdf`, `pdfWorkerUrl` và dòng `GlobalWorkerOptions` từ đó).
- Chỉ render `Document` khi thẻ đã vào khung nhìn (`IntersectionObserver`, `rootMargin: "200px"`); trước đó và khi lỗi
  tải hiện một ô giữ chỗ cùng tỉ lệ 3:4, nền `--app-surface-alt`, có chữ cái đầu của tên sách.
- Bọc ngoài bằng `<div className="book-cover" aria-hidden="true">` (bìa là trang trí; tên sách đã có ở tiêu đề).
- Trong `Library.tsx` nạp bằng `lazy(() => import("./BookCover"))` + `Suspense` với ô giữ chỗ, để thư viện trống không tải
  react-pdf.

### Task 2.3 — Thẻ sách trong `Library.tsx`

Thay `<article className="book-row">…</article>` bằng cấu trúc sau (giữ `section.library-list` và `aria-label` của nó):

```
article.book-card
  BookCover
  div.book-card-body
    h2.book-title (title={book.title})
      button.book-open  ← chữ là tên sách; aria-label = t("Mở ") + book.title; onClick={() => onOpen(book.id)}
    p.book-meta  ← "N trang" + trạng thái xử lý nếu chưa xong (giữ nguyên logic statusText hiện có)
    div.book-progress[role=progressbar]  ← chỉ khi last_page > 1; aria-valuenow = % ; aria-label = t("Tiến độ đọc ") + title
    span.sr-only  ← chuỗi "Đang ở trang X/N (P%)" hiện có
    span.book-due ← giữ nguyên nếu có mục cần ôn
    cảnh báo / thanh tiến độ xử lý ← giữ nguyên điều kiện hiện có
  DropdownMenu ("⋯")  ← trigger: button aria-label = t("Tùy chọn cho ") + title; một item gọi onRemove(book)
```

- Dùng `@radix-ui/react-dropdown-menu` **chỉ nếu** nó đã có trong `frontend/package.json` (kiểm bằng `grep`); nếu chưa
  có thì dùng `<details class="book-menu"><summary aria-label=…>⋯</summary><button …>Xoá …</button></details>`. Không
  cài gói mới.
- `.book-open::after { content: ""; position: absolute; inset: 0; }` trên thẻ `position: relative` để cả thẻ bấm được;
  menu "⋯" có `position: relative; z-index: 1`.
- Giữ tên truy cập cũ của nút xoá: `Xoá <tên> khỏi thư viện`.
- Hiển thị tên: không đổi dữ liệu; chỉ thêm `text-wrap: balance` và giữ `.book-title` (3 dòng).

### Task 2.4 — CSS

`.library-list`: `display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px;`, bỏ đường kẻ.
`.book-card`: `display: flex; gap: 14px; padding: 14px; border: 1px solid var(--app-divider); border-radius: var(--radius-card); background: var(--app-surface); box-shadow: var(--shadow-raised);`
hover: viền `--app-accent`. `.book-cover`: rộng 72 px, tỉ lệ 3:4, bo `--radius-control`, `overflow: hidden`.
`.book-progress`: cao 4 px, bo 999px. Trạng thái trống `.library-empty`: căn giữa, logo 96 px phía trên tiêu đề.
Xoá các quy tắc `.book-row…` không còn dùng.

### Task 2.5 — Sửa test cũ bị ảnh hưởng

Tìm `rg -n "book-row" frontend/tests`. Với mỗi chỗ: đổi `.book-row` → `.book-card`; chỗ nào bấm nút "Tiếp tục"/"Đọc
ngay" để mở sách → đổi sang bấm `getByRole("button", { name: "Mở " + title })`. Test ui-declutter
`a library row shows the reading position and puts a quiet remove action last` sửa thành: thẻ chứa "Đang ở trang 2", và
nút hiển thị duy nhất ngoài nút mở là nút "Tùy chọn cho …". Liệt kê mọi test đã sửa trong báo cáo.

Verify: 5 test mới pass; `rg -n "book-row" frontend/` không còn kết quả.

### Task 2.6 — Gate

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

Commit: `feat: show the library as cover cards with progress and an overflow menu`.
