# Review sau sửa lỗi khi người dùng thử sách

Ngày 2026-10-08. Phạm vi: các sửa đổi Claude ghi trong `handoff.md` mục "Claude fixes after user testing" và phần chat Markdown mới. Đây là review trên mã hiện tại và kiểm thử cục bộ; dự án chưa có commit nền để dựng lại chính xác snapshot trước sửa. Review song song khác được giữ riêng tại [review-claude.md](review-claude.md).

| Phát hiện có thể tái hiện | Kết quả sửa và kiểm tra |
|---|---|
| Xoá sách khi một câu trả lời đang stream trả 204, sau đó luồng chat lỗi và bản ghi chi phí có thể mất vì khoá ngoại đã bị xoá. | API đếm stream chat đang hoạt động, chặn xoá bằng 409 cho đến khi stream kết thúc. Kiểm thử đồng thời xác nhận 409, câu trả lời hoàn tất, `llm_calls` được ghi và vẫn còn sau khi xoá. Kiểm thử ngắt kết nối trước phần thân phản hồi xác nhận bộ đếm được giải phóng và câu trả lời thành `interrupted`. |
| Bookmark con cùng trang với mục Index khiến khoảng trang Index rỗng, để các trang chỉ mục vào tập AI đọc. | Giới hạn loại trừ bằng bookmark cấp 1 kế tiếp. Kiểm thử Index trang 5 có bookmark con ở trang 5 và 7 xác nhận toàn bộ trang 5–10 bị loại. |
| `[p.N]` chỉ xuất hiện trong khối mã/alt ảnh làm renderer bỏ qua nút trích dẫn dự phòng vì trước đó quét regex trên toàn văn bản thô. | Xác định trích dẫn đã hiển thị từ cây Markdown; E2E xác nhận `[p.3]` trong code vẫn là chữ mã, có nút PDF 3 ngoài khối mã. |
| `FASTEMBED_CACHE_PATH` do người dùng đặt trong `backend/.env` bị thay bằng `DATA_DIR/models`. | Ưu tiên giá trị đã đọc từ `.env` khi biến hệ điều hành chưa đặt. Kiểm thử cả mặc định, biến hệ điều hành và `.env`. |
| Trong lúc nhận câu trả lời, dấu `###`/`**` còn hiện dạng thô. | Stream dùng cùng renderer Markdown an toàn; dẫn trang chờ xác minh không mở trang trước khi API trả kết quả cuối. |

Gates sau sửa: backend **73 passed** (44 cảnh báo deprecation), TypeScript và build đạt, Playwright **2 passed** trên FastAPI/SQLite/FakeProvider. Golden SHA-256 vẫn khớp. Build còn cảnh báo chunk JavaScript lớn. HTML thô không được chạy; liên kết `javascript:` không hoạt động. Ảnh kiểm tra: [desktop](screenshots/book-study-markdown-desktop.png), [mobile](screenshots/book-study-markdown-mobile.png).

Giới hạn review: các test không chứng minh ngữ nghĩa của mọi trích dẫn. Chỉ số `verified` xác nhận trang nguồn đã ở trong ngữ cảnh và được phép dùng. Máy chủ riêng của người dùng trên cổng 8765 vẫn chạy phiên mã cũ; chưa khởi động lại vì phiên đó do người dùng mở.
