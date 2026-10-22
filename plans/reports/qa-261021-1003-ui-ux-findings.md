# QA report: lỗi giao diện và điểm cần cải thiện trải nghiệm

Ngày: 2026-10-21 · Nhánh: `main` (aa3fef5 cùng các thay đổi chưa commit của `plans/ui-declutter`) · Loại: rà soát chỉ đọc, không sửa mã.

## Kết luận

Giao diện không có lỗi kỹ thuật nào: không có lỗi console, không tràn ngang ở 375 px, không có vùng bấm nhỏ hơn 24 px, và axe không báo lỗi nghiêm trọng hay tới hạn. Các vấn đề còn lại gồm hai nhóm. Nhóm thứ nhất là lỗi thật: tên sách dài bị cắt không đọc được, trùng nội dung PDF làm app mở sách cũ mà thông báo không nêu tên sách đó (bản đầu ghi nhầm là "không báo", xem mục 2), và một lỗi trợ năng lặp ở mọi màn hình. Nhóm thứ hai là các chỗ làm người dùng khó hiểu hoặc không biết bước tiếp theo.

## Phạm vi và cách kiểm

- Máy chủ thử nghiệm cách ly (dữ liệu tạm, model giả lập, cổng 8792). Không đụng đến app đang chạy trên 8765 hay dữ liệu thật.
- Hai sách: một sách 4 trang tên `study-book`, một sách có tên 90 ký tự.
- 26 màn hình trên ba cấu hình: sáng 1440 px, sáng 375 px, tối 1440 px. Các màn: thư viện trống, hộp thêm sách, thư viện có sách, khung đọc và chat, tổng quan, chương (mở), kiểm tra mức hiểu trước khi ước tính, thuật ngữ, ghi chú, cần luyện lại, cài đặt, chỉnh trang AI đọc, khung đọc với tên dài.
- Kiểm tự động: lỗi console, tràn ngang, chữ bị cắt, vùng bấm nhỏ, axe (wcag2a, wcag2aa, wcag21a, wcag21aa, best-practice).
- Kiểm bằng mắt: ảnh chụp từng màn hình.
- Kết quả thô: `plans/reports/` không lưu; xem lại bằng cách chạy lại script rà (xem phần Giới hạn).

## Lỗi cần sửa

1. **Tên sách dài bị cắt, không đọc được đủ tên.** Ở `Library.tsx:54` (`h2.truncate`) và `Workspace.tsx:71` (`h1.truncate`), chữ bị cắt bằng dấu ba chấm nhưng không có thuộc tính `title`. Trên điện thoại không có hover nên không có cách nào đọc đủ tên. *Hướng sửa:* cho tên sách xuống tối đa hai dòng ở thư viện, và thêm `title` cho tiêu đề khung đọc.

2. **Thêm sách có cùng nội dung PDF nhưng khác tên thì app mở sách cũ, và thông báo không nói đó là sách nào.** Đã kiểm: tải tệp `amazing-long-title…pdf` có nội dung trùng `study-book` thì thư viện vẫn chỉ hiện `study-book`. *Đính chính (2026-10-21, khi lập kế hoạch sửa):* bản đầu của báo cáo ghi "không báo", điều đó sai. App có hiện toast 6 giây "Sách này đã có trong thư viện; mở lại lịch sử cũ.", và `book-flow.spec.ts` có test cho toast này; script rà chụp màn hình sau khi toast đã tắt. Lỗi thật là toast không nêu tên sách đã lưu, nên người dùng mở ra một tên khác với tệp vừa chọn mà không biết vì sao. *Hướng sửa:* toast nêu tên sách đã lưu ("…với tên X").

3. **Lỗi trợ năng lặp trên mọi màn hình.** Axe báo `region` (mức trung bình) cho `input[type=file]` ở `App.tsx:174`: input ẩn nằm ngoài landmark. *Hướng sửa:* đưa input vào trong `<main>` hoặc đánh dấu `aria-hidden` nếu nó không cần được đọc; kiểm lại bằng axe.

4. **Mô tả trong hộp thêm sách bị cắt dở ở mép footer.** `dialog-body` tràn 30 px (scrollHeight 596, clientHeight 566), nên dòng cuối bị cắt giữa chừng và không có dấu hiệu cuộn. *Hướng sửa:* rút ngắn mô tả, hoặc đẩy phần ghi chú xuống dưới lưới trang.

5. **Thanh tab học ở 375 px cắt "Ghi chú" và "Cần luyện lại" không có gợi ý cuộn.** Người dùng điện thoại có thể không biết còn hai thẻ. *Hướng sửa:* thêm mép mờ bên phải hoặc chỉ báo cuộn.

## Điểm cần cải thiện trải nghiệm

6. **Ký hiệu "?" cạnh số trang không có nghĩa khi đọc lần đầu.** Ở `PdfReader.tsx:406` dòng hiện "Trang in 1 · PDF 1 ?". Giải thích chỉ hiện khi hover. *Hướng sửa:* ghi bằng chữ ngắn, ví dụ "số trang in chưa chắc", thay vì dấu hỏi.

7. **Nút gợi ý bị xám không có lý do hiển thị.** Ở `ChatView.tsx:191`, "Tóm tắt chương này" bị khoá khi trang đang mở nằm ngoài mọi chương (ví dụ trang bìa), và lý do chỉ có trong tooltip. Trên cảm ứng không có tooltip. Điểm này không nằm trong phạm vi của đợt declutter. *Hướng sửa:* một dòng nhắc dưới nhóm nút: "Mở một trang trong chương để tóm tắt chương đó."

8. **Trạng thái trống "Cần luyện lại" không hướng dẫn cách có mục.** `PracticeView.tsx:74` và `:78` chỉ nói "Chưa có mục nào". *Hướng sửa:* thêm một câu: "Trả lời câu hỏi trong Kiểm tra mức hiểu để có mục ở đây."

9. **Hộp thêm sách còn nhiều thông tin cùng lúc.** Thanh trượt, hai ô số trang, nút Trước/Sau, ô "Xem quanh trang", lưới thumbnail và ước tính đều hiện cùng lúc. Đây là nhóm cần giảm rườm rà tiếp theo sau khi đợt declutter không chạm vào hộp này.

## Bổ sung khi lập kế hoạch sửa (2026-10-21)

Hai lỗi tìm thấy khi đo để viết [kế hoạch sửa](../ui-fixes/plan.md), cũng trên máy chủ thử nghiệm cách ly:

10. **Ô "Xem quanh trang" không nhận số có hai chữ số khi gõ.** Ô nhảy về đầu cửa sổ 12 trang sau mỗi phím, nên gõ "30" trên sách 300 trang thì ô hiện 1 và lưới vẫn ở trang 1. Ô này có ở cả hộp thêm sách và hộp chỉnh trang AI đọc.
11. **Đổi cửa sổ thumbnail làm hiện chớp một hộp thoại "Đang kiểm tra tệp…" và chuyển focus sang nút "Đóng" của hộp đó.** Gặp trên bản hiện tại khi nhấn "Sau". Nguyên nhân: react-pdf 11 mặc định `suspense=true`, nên mỗi thumbnail mới làm cả hộp thoại rơi vào Suspense của `App.tsx`. Khung đọc PDF đã tắt tùy chọn này, còn hai hộp thoại chọn trang thì chưa. Hậu quả trong lần chạy thử: nhấn Enter ở ô trang thì phím Enter đó bấm trúng nút "Đóng" và đóng hộp thêm sách.

## Đã kiểm và không có vấn đề

- Lỗi console: 0 trên mọi màn hình.
- Tràn ngang: 0 px trên mọi màn hình, kể cả 375 px.
- Vùng bấm nhỏ hơn 24 px: 0.
- Chữ bị cắt không dùng dấu ba chấm: 0.
- Chế độ tối: khung chương và thư viện hiển thị đúng tương phản.
- Trạng thái thư viện trống và khung thêm sách với tên dài: hiển thị đủ tên trong hộp thoại.

## Giới hạn

- Chỉ kiểm bằng Chrome. Chưa chạy WebKit cho bước này, nên có thể có khác biệt với app Mac.
- Chỉ dùng sách mẫu 4 trang và model giả lập. Chưa kiểm sách thật, sách nhiều chương, hay sách có nhiều bảng và công thức.
- Giao diện tiếng Anh chưa được rà trong đợt này.
- Chưa có kiểm tra bằng trình đọc màn hình. Axe không thay được việc nghe thực tế.
- Không sửa mã. Các hướng sửa chỉ là đề xuất.

## Câu hỏi còn mở

1. Bạn muốn ưu tiên mục nào trước: 1 và 2 (lỗi thật), hay 6 và 7 (dễ hiểu)?
2. Với mục 2, bạn muốn app cảnh báo rồi vẫn mở sách cũ, hay hỏi trước khi thêm?
