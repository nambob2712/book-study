---
title: "Visual refresh: Book Study đẹp hơn, dễ dùng hơn, ít rườm rà hơn"
description: "Năm phase: nền tảng thị giác, thư viện, khung làm việc, khung học, hộp thoại. Mỗi phase có ảnh trước/sau và gate đo được."
status: in-progress
priority: P2
effort: 3d
branch: main
tags: [frontend, design, ux]
created: 2026-11-10
---

# Plan: Visual refresh

## Bối cảnh

Hai đợt trước ([ui-declutter](../ui-declutter/plan.md), [ui-fixes](../ui-fixes/plan.md)) sửa lỗi và bớt chữ, nhưng
chưa đụng tới *ngôn ngữ thị giác*. Ảnh chụp ngày 2026-11-10 (máy chủ thử nghiệm cách ly, model giả, Chrome,
1440 × 900) nằm trong [`evidence/`](evidence/). Kết quả mong muốn: app trông như một sản phẩm được thiết kế có chủ
đích, người mới biết ngay bấm vào đâu, và mỗi màn hình có ít thứ tranh sự chú ý hơn hiện tại.

## Hiện trạng (có bằng chứng)

| # | Vấn đề | Bằng chứng |
|---|---|---|
| 1 | Không có thang đo thị giác: 34 cỡ chữ khác nhau, 5 kiểu bo góc (2–5 px), mọi nút đều đậm 550, không có thang khoảng cách. | `frontend/src/styles.css` (đếm bằng grep) |
| 2 | Mọi khối đều viền xanh mảnh 1 px; không có lớp nổi/chìm, nên nút chính, nút phụ, ô nhập và thẻ trông giống nhau. | [`before-05-reader-chat-answer.png`](evidence/before-05-reader-chat-answer.png) |
| 3 | Thư viện là danh sách chữ trần: tên tệp làm tên sách, không bìa, nút "Tiếp tục / Xoá" lơ lửng giữa hàng, nửa dưới màn hình trống. | [`before-03-library.png`](evidence/before-03-library.png) |
| 4 | Logo vẫn là chữ "K" (Book Keeper) trong khi tên app đã là Book Study. | cùng ảnh |
| 5 | Khung làm việc có 4 tầng chrome trước khi tới nội dung: header (3 điều khiển) → thanh công cụ (9 điều khiển) → dòng "Trang in…" → 6 tab. | [`before-05-reader-chat-answer.png`](evidence/before-05-reader-chat-answer.png) |
| 6 | Chat: trích dẫn chưa xác minh hiện nguyên văn màu đỏ `[PDF 4 · Chưa xác minh]` giữa câu; ba gợi ý là ba hộp viền; ô "Suy nghĩ sâu" và dòng hướng dẫn phím luôn hiện. | cùng ảnh |
| 7 | Thẻ chương: cả thẻ tô vàng; nhãn kỹ thuật "PDF 2–2 · Mục lục PDF", "Hoàn tất"; ba nút hoạt động cùng trọng lượng. | [`before-06-chapter.png`](evidence/before-06-chapter.png) |
| 8 | Cài đặt: một cột dài năm mục, `select` gốc của trình duyệt, tiền hiện 4 số lẻ ("$0,0000 / $2,0000"), cảnh báo thiếu key trông như ô nhập. | [`before-08-settings.png`](evidence/before-08-settings.png) |

## Nguyên tắc thiết kế

1. **Trang sách là nhân vật chính.** Chrome lùi lại: ít viền, ít chữ đậm, màu nhấn chỉ dùng cho *một* hành động chính
   mỗi vùng.
2. **Bớt trước khi thêm.** Mỗi phần tử mới phải thay hoặc gộp phần tử cũ. Mỗi phase ghi số điều khiển trước/sau.
3. **Một hệ token.** Mọi cỡ chữ, khoảng cách, bo góc, bóng lấy từ token; không viết số lẻ trong component.
4. **Giữ bản sắc.** Giữ bảng màu xanh mực + nền giấy ấm + vàng sữa cho "đang ở đây", giữ font hệ thống cho giao
   diện và chữ viết tay cho tên app. Không thêm thư viện UI, không thêm font tải từ mạng.
5. **Không đổi hợp đồng dữ liệu.** Không sửa backend, prompt, eval, trích dẫn theo trang PDF, một chat mỗi sách.
6. **Giữ thành quả trợ năng.** Tương phản ≥ 4.5:1 (chữ) và ≥ 3:1 (viền ô), vùng bấm ≥ 24 px, Reduce Motion, axe sạch.

## Quy tắc cho model thực hiện (đọc trước phase 0)

1. Làm đúng thứ tự phase 0 → 1 → 2 → 3 → 4a → 4b → 5; trong một phase làm đúng thứ tự task. Mỗi phase một commit.
2. Chỉ sửa file mà phase nêu. Không sửa `backend/` (trừ khi phase ghi rõ), `prompts/`, `eval/`, `data/`,
   `backend/.env`, `macos/`, và không đụng `plans/presentation-videos/`, `video-github/`, `video-japanese/`.
3. Viết test trước, chạy và thấy fail đúng lý do, rồi mới sửa mã. Không nới điều kiện, không xoá assertion để test xanh.
4. Lệnh `playwright`, `test:e2e`, `webkit-smoke`, `reader-audit.mjs` phải chạy **ngoài sandbox**. Lỗi `SIGABRT` hoặc
   `MachPortRendezvous` nghĩa là sandbox đang bật, không phải test hỏng.
5. Test server phục vụ `frontend/web-out`: sau mỗi lần sửa `frontend/src` phải `npm --prefix frontend run build` rồi mới
   chạy test lẻ (`test:e2e` tự build). Build cũng làm app của người dùng ở cổng 8765 đổi theo sau khi tải lại; không dừng
   app đó, không dùng cổng 8765.
6. Mọi chuỗi mới qua `t()` và có bản tiếng Anh trong `frontend/src/locale.ts` (khoá trùng là lỗi TypeScript). Không
   thêm màu, font, thư viện. Chỉ dùng token của phase 1.
7. Giữ nguyên tên truy cập (accessible name) của mọi nút, tab, ô nhập, trừ chỗ phase ghi rõ đổi.
8. Sau mỗi thay đổi thanh công cụ: đo ở 375 px, `scrollWidth ≤ clientWidth`.
9. Không push. Không chạy `scripts/install-mac-apps.sh`.
10. Cuối mỗi phase: gửi ảnh trước/sau cho người dùng và **chờ họ xem** trước khi sang phase kế.

## Các phase

| Phase | File | Việc | Điều khiển trước → sau |
|---|---|---|---|
| 0 | [phase-00-logo.md](phase-00-logo.md) | Kiểm và commit logo mới (mã đã sửa, chưa kiểm) | — |
| 1 | [phase-01-foundation.md](phase-01-foundation.md) | Token chữ, độ đậm, bo góc, bóng, đường kẻ; không đổi bố cục | 0 → 0 |
| 2 | [phase-02-library.md](phase-02-library.md) | Thẻ sách có bìa, thanh tiến độ, menu "⋯" | 2 nút mỗi sách → 1 thẻ + 1 menu |
| 3 | [phase-03-workspace-bar.md](phase-03-workspace-bar.md) | Gộp header và thanh công cụ; menu "⋯" | 4 tầng → 2; 12 điều khiển lộ → 8 |
| 4a | [phase-04a-tabs-merge.md](phase-04a-tabs-merge.md) | Gộp 6 tab còn 4 (chỉ cấu trúc) | 6 tab → 4 |
| 4b | [phase-04b-study-polish.md](phase-04b-study-polish.md) | Chat dạng bong bóng, chip trích dẫn, thẻ chương | chat 6 lộ → 4 |
| 5 | [phase-05-dialogs.md](phase-05-dialogs.md) | Cài đặt gọn, tiền 2 số lẻ, trạng thái thống nhất, rà chế độ tối | Cài đặt 5 mục lộ → 2 |

## Tiến độ

| Phase | Trạng thái | Bằng chứng |
|---|---|---|
| Đổi tên Book Study | xong, commit `7cee567` | — |
| 0 | xong, commit `6c9401a` | `evidence/after-phase0-library-light.png`, `after-phase0-reader-{light,dark}.png` |
| 1 | xong, commit `0772530` | `evidence/after-phase1-{library,reader,chapter,settings}-*.png` |
| 2 | xong, commit `112d6d3` | `evidence/after-phase2-library-light.png`, `after-phase2-empty-library.png` |
| 3 | xong, commit `5359ead` | `evidence/after-phase3-reader-{light,dark,700}.png`; 68 e2e đạt (chỉ ngưỡng chuẩn bị 1200 trang 16,9 s > 15 s, đã biết), WebKit smoke đạt. Logo vẫn hiện ở màn hẹp (test thương hiệu yêu cầu); nút Mục lục thành biểu tượng ở ≤480 px; chọn model chat nằm trong menu "⋯". |
| 4a | xong, commit `7d69488` | `evidence/after-phase4a-chapter-light.png`; 72 e2e đạt (chỉ ngưỡng 1200 trang đã biết), WebKit smoke đạt. Tab "Cần luyện lại" đổi chữ thành "Luyện tập" (tiếng Anh "Practice"). |
| 4b | xong, commit `345d052` | `evidence/after-phase4b-{chat,chapter}-light.png`, `after-phase4b-reader-dark.png`; 82 e2e đạt (chỉ ngưỡng 1200 trang đã biết), WebKit smoke đạt. Tên model bỏ khỏi dòng meta; dòng gợi ý phím giữ chỗ bằng `visibility` (xem decisions.md). |
| 5 | xong | `evidence/after-phase5-{library,settings}-{light,dark}.png`, `after-phase5-chapter-dark.png`; 98 e2e đạt, 1 bỏ qua; backend 316; WebKit smoke đạt. Ngưỡng 1200 trang đã nâng lên 20 s (đo 15,9 s). Ảnh Ghi chú và Luyện tập: `after-phase5-{notes,practice}-light.png`. Xem mục Kết quả. |

Mức chi tiết: phase 0 và 1 là các bước máy móc. Phase 2–5 là đặc tả có test viết trước, giống phase 3–6 của
`ui-fixes` (đã được Haiku làm xong theo cách này). Chưa phase nào được chạy thử trên worktree tạm.

## Cách làm mỗi phase

1. Chụp ảnh "trước" của các màn hình phase đó (script có sẵn: `plans/ui-fixes/evidence/reader-audit.mjs`).
2. Viết/sửa test trước cho hành vi thay đổi (điều khiển chuyển vào menu, tab gộp), thấy fail, rồi mới sửa mã.
3. Sửa `frontend/src` (chủ yếu `styles.css`, `Library.tsx`, `Workspace.tsx`, `PdfReader.tsx`, `StudyPanel.tsx`,
   `ChatView.tsx`, `SettingsDialog.tsx`, `locale.ts`). Mọi chuỗi mới có bản tiếng Anh.
4. Đo thanh công cụ ở 375 px (`scrollWidth ≤ clientWidth`) mỗi khi đổi phần tử của nó.
5. Chụp ảnh "sau", đặt cạnh ảnh "trước" trong `evidence/`, gửi bạn xem **trước khi** sang phase kế.

## Gate chung (cuối mỗi phase)

- `npm --prefix frontend run typecheck` thoát 0.
- `PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests` — 316 passed (không đổi backend).
- `npm --prefix frontend run test:e2e` — 0 failed ngoài test 1200 trang đang chờ quyết định; test đổi tên
  truy cập phải được cập nhật có chủ đích và liệt kê trong báo cáo phase.
- `python3 scripts/webkit-smoke.py` — passed.
- Tương phản token (script tính sẵn trong `plans/ui-fixes/reader-scorecard.md`): chữ ≥ 4.5:1, viền ô ≥ 3:1, cả
  sáng và tối.

## Ngoài phạm vi

Tìm kiếm trong sách (⌘F), VoiceOver, đổi backend, đổi bảng màu thương hiệu, thêm thư viện component, hiệu ứng
chuyển cảnh trang trí. Phần kiểm tay app Mac và ngưỡng 1200 trang của `ui-fixes` vẫn mở, không thuộc plan này.

## Rủi ro

- **Test phụ thuộc tên nút/tab** (63 test e2e): gộp tab và đưa nút vào menu sẽ làm đỏ nhiều test. Giảm rủi ro: giữ
  nguyên tên truy cập, chỉ đổi vị trí; phase 4 là phase tốn công test nhất.
- **Ảnh bìa** tăng tải khi thư viện có nhiều sách: chỉ render bìa khi thẻ vào khung nhìn, rộng 120 px.
- **Mã chưa commit**: phần đổi tên "Book Study" sẽ được commit trước phase 1 (quyết định 4).

## Quyết định của bạn (2026-11-10)

1. **Logo: vẽ lại, dựa trên logo cũ.** Giữ tông màu (xanh mực, nền xanh nhạt, quyển sách mở) và hình dáng huy hiệu
   bo góc; cải thiện thị giác: nét gọn hơn, đọc được ở 16 px, chữ "K" thay bằng dấu hiệu hợp tên Book Study. Được
   phép thêm hiệu ứng: chuyển sắc nhẹ, bóng đổ trong huy hiệu, và một chuyển động ngắn khi mở app (tắt khi bật
   Reduce Motion). Làm trong phase 2: đưa bạn 2–3 phương án SVG để chọn trước khi thay; sau đó cập nhật
   `frontend/src/assets/brand/*.svg`, favicon và biểu tượng Mac (`scripts/generate-mac-icon.sh`). Test
   `brand-theme.spec.ts` yêu cầu logo là tệp cục bộ và hiện ở màn hình hẹp; giữ nguyên hai điều đó.
2. **Tab: gộp 6 còn 4 trước, rồi mới làm đẹp.** Phase 4 chia hai bước: 4a gộp (chỉ đổi cấu trúc, test xanh lại), 4b
   làm đẹp chat và thẻ chương.
3. **Ảnh bìa: dùng trang 1 của PDF.**
4. **Commit: được.** Commit phần đổi tên "Book Study" trước khi bắt đầu, rồi mỗi phase một commit (4a và 4b là hai
   commit). Không push.

## Kết quả (2026-11-11)

Cả sáu phase (0, 1, 2, 3, 4a, 4b, 5) đã xong, mỗi phase một commit, chưa push.

**Kiểm chứng (nhãn: đo thật trên máy này, bằng provider giả).** Backend 316 passed. E2E 98 passed, 1 skipped, 0 failed sau lần
chạy cuối. Ngưỡng 1200 trang nâng từ 15 s lên 20 s theo quyết định của bạn; lần đo cuối 15,9 s, nhảy trang 7 ms, 41 mốc. WebKit smoke đạt ở mọi phase. Chưa đo bằng người dùng thật, chưa chạy với model thật.

**Điều khiển lộ trên màn đọc:** 4 tầng chrome → 2 (một thanh + tab); 6 tab → 4; cài đặt 5 mục lộ → 2 (ngôn ngữ, model); trích dẫn chưa
xác minh không còn in nguyên văn giữa câu.

**Ảnh trước/sau** trong `evidence/`: thư viện (`before-03` → `after-phase5-library-*`), chat (`before-05` → `after-phase4b-chat-light`),
chương (`before-06` → `after-phase4b-chapter-light`, `after-phase5-chapter-dark`), ghi chú (`before-07`, chưa chụp lại: không đổi), cài đặt
(`before-08` → `after-phase5-settings-*`), thư viện trống (`before-01` → `after-phase2-empty-library`).

**Khác với plan ban đầu**
- Logo vẫn hiện ở màn hẹp (test thương hiệu yêu cầu); nút Mục lục thành biểu tượng ở ≤ 480 px; chọn model chat nằm trong menu "⋯".
- Trạng thái tải dùng chung một quy tắc `::before` cho `.loading-line`, `.workspace-loading`, `.library-loading` thay vì phần tử `.skeleton`;
  các fallback Suspense trần (`<p role="status">`) chưa có thanh khung xương.
- Lớp phủ hộp thoại: sáng dùng 45% `--app-ink` như plan; tối dùng đen 55% vì ink ở chế độ tối là màu sáng.
- Bìa sách ở thư viện được làm dịu `brightness(.85)` ở chế độ tối như trang PDF (lỗi tìm thấy khi rà chế độ tối).
- Lỗi thật tìm thấy nhờ test: dòng gợi ý phím ẩn bằng `display` làm lệch bố cục giữa nhấn và nhả chuột nên mất cú bấm gợi ý nhanh; đã đổi sang `visibility`.
- Bản soát unslop (người dùng chọn gộp vào 4b và 5, giữ font hệ thống, bỏ bóng màu và hiệu ứng của logo): tiêu đề phụ không viết hoa giãn chữ,
  tab chỉ gạch chân, bỏ tên model khỏi dòng meta, nút + thành biểu tượng, đệm theo lưới 4 px, dấu ✓ thành biểu tượng, xoá CSS chết `.model-menu`.
- Tiền ở Cài đặt và hai bước xác nhận dùng 2 số lẻ, bỏ số token; câu ngân sách nay đọc "$2,00 / $2,00; còn tối đa dưới $0,01" khi còn dưới một xu.

**Việc chưa làm**
- Test 1200 trang (ngưỡng 15 s) vẫn đỏ; cần quyết định nâng ngưỡng hoặc tối ưu `prepare`.
- Skeleton cho các fallback Suspense trần; chụp lại màn Ghi chú và Luyện tập sau khi đổi tên tab.
- Chưa chạy bản cài đặt Mac (`scripts/install-mac-apps.sh`, để người dùng chạy); chưa kiểm bằng VoiceOver (ngoài phạm vi từ 2026-10-21).
