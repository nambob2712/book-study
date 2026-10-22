# Kịch bản video: Trả lời có nguồn theo hai nhánh

> Bản thuyết trình hiện hành: [kịch bản tiếng Nhật, giải thích ngắn và ít số liệu](video-script-ja.md), theo yêu cầu ngày 2026-10-12. Bản tiếng Việt chi tiết dưới đây được giữ làm tài liệu đối chiếu.

**Thời lượng:** khoảng 4 phút 10 giây · **Lời thoại:** tiếng Việt · **Demo luận văn:** giao diện tiếng Anh · **Cập nhật:** 2026-10-10

Ứng dụng mặc định dùng tiếng Việt cho việc học hằng ngày; tiếng Anh dành cho demo luận văn. Tiếng Nhật không còn là ngôn ngữ ứng dụng. Các lượt đánh giá và ảnh JA cũ chỉ là [bằng chứng lịch sử](../plans/book-study-mvp/evidence.md), không dùng làm hình minh họa trạng thái hiện hành.

**Quy ước nguồn:** [Đo] là lượt API Claude Haiku 5.5 thật trên PDF *Think Python, 2nd Edition* (244 trang); [Ước tính] là tình huống giả định, chưa chạy trên sách được nêu; [Mô phỏng] là giao diện hoặc câu trả lời từ FakeProvider/câu trích chèn bởi bài kiểm tra. Bộ câu hỏi tiếng Anh do Codex soạn và bản dịch tiếng Việt do Codex viết, đều chưa được người dùng duyệt. Ghi rõ [Mô phỏng] trên ảnh nếu dùng bản chụp kiểm thử; chỉ gọi hình là câu trả lời Haiku thật khi quay riêng một lượt API thật. Ghi nguồn sách trên màn hình hoặc phần mô tả: **Allen B. Downey, *Think Python, 2nd Edition*, Green Tea Press, CC BY-NC 3.0** ([nguồn và giấy phép](../eval/source.md)).

## Cảnh 1 — Câu hỏi cần nguồn (0:00–0:25)

**Hình:** Giao diện tiếng Anh: PDF bên trái, câu hỏi và câu trả lời bên phải. Dùng *Think Python* và hiện nhãn [Mô phỏng] nếu cảnh lấy từ bài kiểm thử.

**Lời thoại:** “Đây là ứng dụng học PDF trên máy của tôi. Tôi chọn những trang AI được đọc, rồi hỏi về một đoạn, một chương hoặc cả sách. Khi câu trả lời có nguồn trong sách, tôi có thể mở đúng trang PDF để tự kiểm tra.”

**Chữ:** Chọn trang → Hỏi → Kiểm tra nguồn.

## Cảnh 2 — Vì sao câu hỏi cả sách khó (0:25–0:55)

**Hình:** Một câu hỏi về chương cạnh câu hỏi nối nhiều chương; vẽ năm đoạn truy xuất bên cạnh nhiều chương liên quan.

**Lời thoại:** “Cách tìm vài đoạn liên quan thường đủ cho câu hỏi hẹp. Với câu hỏi cần nối nhiều phần sách, năm đoạn có thể bỏ sót nguồn quan trọng. Bản Luna trước đó để model tự viết số trang; phép đo cũ cho thấy chỉ 29 trong 45 lượt trích ở 16 câu cả sách có đáp án khớp danh sách trang kỳ vọng.”

**Chữ:** Luna EN cũ: 29/45 lượt trích đúng trang kỳ vọng [Đo, bộ nhỏ].

## Cảnh 3 — Hai nhánh hiện hành (0:55–1:35)

**Hình:**

```text
Câu hỏi → phân loại phạm vi
          ├─ Đoạn/chương → tìm vài đoạn liên quan
          └─ Cả sách → chọn 3–5 chương từ tóm tắt
                        → gửi các trang được phép của chúng
```

Thêm chú thích nhỏ: `BOOK_BRANCH_MODE=whole` gửi toàn bộ trang đã chọn và dùng cache một giờ; `select` là mặc định VI/EN. Không vẽ nút chọn nhánh trong UI vì đó là cấu hình ứng dụng.

**Lời thoại:** “Ứng dụng có hai đường trả lời. Câu hỏi hẹp lấy đoạn liên quan. Câu hỏi cả sách mặc định chọn vài chương từ bản tóm tắt đã lưu rồi gửi các trang thuộc chương đó. Nếu bước chọn lỗi, ứng dụng có thể trở về đường gửi cả sách. Người dùng vẫn có thể cấu hình để luôn dùng đường cả sách.”

**Chữ:** Chỉ các trang người dùng cho phép mới vào nguồn trích.

## Cảnh 4 — Trích dẫn và kiểm tra lại (1:35–2:10)

**Hình:** Bấm trích dẫn; PDF nhảy đến trang vật lý và tô sáng câu khi khớp lớp chữ. Cho thấy trạng thái không tô sáng khi không tìm được câu, vẫn mở trang.

**Lời thoại:** “Với Haiku, Citations API trả vị trí và câu trích trong tài liệu đã gửi. Ứng dụng đổi vị trí đó thành trang PDF. Bấm vào trích dẫn để mở trang; nếu tìm được nguyên văn trên lớp chữ, app tô sáng. Trỏ tới một câu có thật chưa chứng minh câu ấy hỗ trợ mọi ý của lời giải, nên tôi vẫn kiểm tra kết quả.”

**Chữ:** Có nguồn văn bản ≠ mọi ý đều đúng.

## Cảnh 5 — Số đo thật trên hai ngôn ngữ (2:10–2:55)

**Hình:** Bảng này; nhấn mạnh mẫu số và nhãn [Đo]. Mỗi ngôn ngữ có 30 câu gộp; strict precision chỉ tính 16 câu cả sách **có đáp án**, còn chi phí chia cho 17 câu phạm vi sách, gồm một câu không có đáp án.

| Haiku [Đo] | `whole` | `select` mặc định |
|---|---:|---:|
| EN: strict trích đúng trang kỳ vọng | 83/133 = 0,624 | 89/142 = 0,627 |
| EN: USD/câu phạm vi sách | 0,044112 | 0,006638 |
| VI: strict trích đúng trang kỳ vọng | 72/128 = 0,5625 | 87/147 = 0,592 |
| VI: USD/câu phạm vi sách | 0,032561 | 0,007771 |

**Lời thoại:** “Trên hai bộ 30 câu, chọn chương trước khi trích dẫn giúp giảm chi phí mỗi câu cả sách. Điểm strict theo danh sách trang kỳ vọng tăng nhẹ ở tiếng Anh và tăng ở tiếng Việt. Vì cả hai ngôn ngữ đạt điều kiện không giảm điểm strict và giảm chi phí, tôi đặt chọn chương làm mặc định.”

## Cảnh 6 — Giới hạn cần nói thẳng (2:55–3:30)

**Hình:** Bốn dòng đơn giản: “VI ±1: 0,797 → 0,741”, “Question hit: 29/29 → 28/29”, “1 fallback `whole`”, “Bộ câu hỏi chưa được duyệt”.

**Lời thoại:** “Kết quả không tốt hơn ở mọi cách chấm. Với tiếng Việt, precision cho phép lệch một trang giảm từ 0,797 xuống 0,741; số câu có trích dẫn trúng trang kỳ vọng giảm từ 29 xuống 28 trên 29 câu có đáp án. Một câu phải trở lại đường cả sách. Các lượt `whole` và `select` chạy ở thời điểm khác nhau, nên đây không phải thử nghiệm A/B đồng thời. Danh sách trang kỳ vọng có thể bỏ sót nguồn hợp lý.”

**Chữ:** [Đo] trên một sách, không phải bảo đảm cho mọi sách.

## Cảnh 7 — Demo và kết (3:30–4:10)

**Hình:** Từ thư viện tiếng Anh mở sách, hỏi một câu nối hai chương, nhìn nhánh đã chọn, bấm trích dẫn, kiểm tra câu trong PDF. Chỉ hiển thị một kết quả đã quan sát được; ảnh kiểm thử giữ nhãn [Mô phỏng].

**Lời thoại:** “Điểm tôi muốn kiểm chứng là đường đi từ câu hỏi tới trang nguồn: ứng dụng chỉ đọc trang được phép, chọn phạm vi phù hợp, và để tôi mở trang gốc. Trên sách thử nghiệm, mặc định mới rẻ hơn theo ledger và strict precision ở câu cả sách không giảm. Để kết luận chất lượng câu trả lời rộng hơn, cần người dùng duyệt bộ câu hỏi và kiểm tra thêm sách khác.”

**Chữ:** Kết quả đo, giới hạn và dữ liệu nguồn: [evidence.md](../plans/book-study-mvp/evidence.md).

## Số đo và lời nhắc khi dựng

- [Đo] Nguồn chính là [bảng v7 trong evidence.md](../plans/book-study-mvp/evidence.md). Chỉ số strict so trang PDF vật lý với danh sách trang đã đóng băng; số lần trích nhiều hơn không tự chứng tỏ câu trả lời tốt hơn. VI `select` có một fallback `whole`.
- [Đo] VI `select` còn có TTFT p50 ở câu cả sách **4.621 ms**, so với **3.710 ms** ở `whole`; thời gian này chưa tính bước chọn chương và đếm token. EN `select` giảm nhẹ strict và ±1 precision tổng thể dù strict ở câu cả sách tăng. Các chỉ số phụ và mẫu số nằm trong evidence.
- [Đo lịch sử] So sánh Luna EN với Haiku EN `whole` đổi cả model và cấu trúc trả lời: strict cả sách 29/45 = 0,644 Luna so với 83/133 = 0,624 Haiku; chi phí trung bình trên toàn bộ 30 câu là USD 0,001373 so với 0,025370. Đây không phải phép tách riêng tác dụng của Citations API. Kết quả JA chỉ lưu ở evidence lịch sử.
- [Ước tính riêng, không đọc như số đo v7] Kịch bản cũ về 20 câu trên sách 450 trang giả định 16 câu hẹp, 4 câu cả sách và nhánh `whole`: khoảng USD 0,02 nếu chỉ tìm đoạn; 0,49 nếu gửi cả sách mọi lần; 0,30 cho hai nhánh. Đây không phải chi phí mặc định `select` hiện nay và chưa đo trên sách 450 trang. Giá giả định trong bản tính cũ cần kiểm lại ở [model_catalog.py](../backend/app/model_catalog.py) trước khi sử dụng trên video.
