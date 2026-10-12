# Book Keeper

(formerly Book Study Assistant)

Ứng dụng chạy trên máy Mac để đọc sách PDF tiếng Anh có lớp chữ. Bạn chọn chính xác những trang AI được đọc, rồi xem PDF cạnh chat, tổng quan, tóm tắt chương và thuật ngữ. Mỗi sách có một lịch sử chat riêng. Trích dẫn dùng số trang vật lý của PDF và có thể nhấp để quay lại trang gốc; nhãn trang in được hiển thị thêm khi xác định được.

## Bắt đầu

Cần Python qua [`uv`](https://docs.astral.sh/uv/), Node.js/npm và Git. Ứng dụng không dùng Docker.

```sh
scripts/setup.sh
```

Lệnh này tạo `backend/.env` với quyền đọc chỉ cho tài khoản của bạn. Claude Haiku 5.5 là model mặc định cho phân tích và chat; đặt `ANTHROPIC_API_KEY` trong tệp riêng tư đó để dùng Claude thật. GPT-6 Luna và Sol vẫn có trong danh mục; nếu Haiku chưa có khóa, mặc định chuyển sang model có khóa (thường là Luna) và giao diện báo trạng thái khóa theo từng nhà cung cấp. Không đặt khóa trong trình duyệt hoặc file ví dụ. Nếu đã có `.env`, thiết lập mới được bổ sung mà không ghi đè các dòng cũ. Sách cũ giữ nguyên model và ngôn ngữ của bản đồ học cho tới khi bạn chọn xử lý lại.

```sh
scripts/start.sh
```

Mở `http://127.0.0.1:8765`. Ứng dụng chỉ chấp nhận yêu cầu có `Host` là `127.0.0.1` hoặc `localhost`; tên miền khác bị từ chối. Giữ Terminal mở trong lúc sử dụng; nhấn Ctrl+C để dừng. Nếu cần đổi cổng, sửa `APP_PORT` trong `backend/.env` trước khi chạy. Script chỉ dùng cổng đã chọn; nó sẽ báo PID nếu cổng đang bị ứng dụng khác chiếm. Khi thay khóa, hãy khởi động lại ứng dụng.

## Mở như một app Mac (không cần Terminal)

Chạy một lần để tạo hai app trong `~/Applications` (cần Command Line Tools: `xcode-select --install`):

```sh
scripts/install-mac-apps.sh
```

- **Book Keeper**: app có cửa sổ riêng và biểu tượng BK ở Dock. Khi mở, app khởi động server nếu chưa chạy rồi hiển thị giao diện ngay trong cửa sổ (WKWebView), không cần trình duyệt. **Cmd+Q hoặc đóng cửa sổ** sẽ thoát và dừng server; nếu có sách đang lập chỉ mục hoặc phân tích, app hỏi lại trước khi thoát. Menu **Sửa** cho phép Cmd+C/V/A, **Xem → Tải lại** (Cmd+R), **Trợ giúp → Xem log** (`~/Library/Logs/BookStudyAssistant/app.log`). Liên kết mở cửa sổ mới, như PDF gốc, sẽ mở bằng trình duyệt mặc định.
- **Stop Book Keeper**: dự phòng khi server chạy mà không có app mở, ví dụ server mở bằng `scripts/start.sh`. Chỉ dừng server do repo này khởi động.

Để mở nhanh: chuột phải biểu tượng ở Dock → *Options → Keep in Dock*. Nếu chuyển thư mục repo, chạy lại `scripts/install-mac-apps.sh`. Các app này chỉ dành cho máy của bạn và chỉ được ký ad-hoc. Nếu có bản app cũ vẫn đang chạy, thoát nó trước khi mở bản mới.

Biểu tượng BK được đóng gói sẵn trong `macos/AppIcon.icns`. Khi thay SVG nguồn, chạy `scripts/generate-mac-icon.sh` để tạo lại; script cần `rsvg-convert` và ImageMagick.
Chữ thương hiệu dùng Dancing Script tự lưu trên máy; giấy phép OFL nằm ở `frontend/third-party-licenses/dancing-script-OFL.txt`.

## Sử dụng

1. Chọn hoặc thả PDF vào thư viện. Rà các trang màu xám, khoảng trang và chi phí **ước tính** trước khi bắt đầu.
2. Màn hình đọc mở ngay; PDF luôn đọc được trong lúc lập chỉ mục và phân tích. Chat mở khi lập chỉ mục xong. Mỗi chương xuất hiện khi phân tích xong.
3. Chọn đoạn chữ trong PDF để **Giải thích**, **Hỏi**, tô sáng hoặc ghi chú. Thẻ **Ghi chú** gom các mục đã lưu theo chương; bạn cũng có thể lưu câu trả lời chat vào đó. Ghi chú cá nhân không được coi là nguồn trích dẫn của sách.
4. Dùng tóm tắt chương hoặc tổng quan để lấy kết quả đã có trong bản đồ học. Với Claude, câu hỏi về đoạn/chương gửi các đoạn liên quan; câu hỏi về cả sách mặc định yêu cầu chọn 3–5 chương từ tóm tắt đã lưu và chỉ gửi các trang được phép thuộc những chương đó làm nguồn trích. Nếu kết quả còn 1–5 chương hợp lệ sau khi bỏ chỉ số lạ và trùng, app vẫn dùng các chương đó. Dòng trạng thái hiện số chương. Khi chọn chương thất bại, app gửi prompt chứa toàn bộ trang đã chọn tới API đếm token của Anthropic; lượt tạo câu trả lời chỉ dùng toàn bộ các trang đó nếu số đếm không vượt `BOOK_FALLBACK_WHOLE_MAX_TOKENS` (mặc định 150.000 token). Nếu vượt ngưỡng hoặc đếm lỗi, lượt trả lời tìm đoạn trên các trang đã chọn. Prompt của chương đã chọn vượt biên 98K token cũng chuyển sang tìm đoạn. Để chủ động dùng toàn bộ trang đã chọn và cache một giờ cho câu hỏi cả sách, đặt `BOOK_BRANCH_MODE=whole` trong `backend/.env` rồi khởi động lại ứng dụng; giới hạn fallback mới không áp dụng cho lựa chọn chủ động này. Nếu tệp `.env` cũ đã đặt `whole`, giá trị đó vẫn được giữ. Trích dẫn Claude dùng vị trí do API trả về; bấm vào chip để mở trang và tìm tô sáng câu được trích. Nếu không tìm thấy câu trên lớp chữ PDF, app vẫn mở trang và đếm lần fallback. Dòng trạng thái hiển thị chi phí **ước tính** cho lời gọi trả lời ở nhánh cả sách. **Dừng** giữ phần câu trả lời đã nhận để thử lại sau.
5. Trong **Cài đặt**, chọn `Tiếng Việt` hoặc `English`; lựa chọn áp dụng ngay và quyết định ngôn ngữ của câu trả lời và bản đồ học mới. Bản đồ học cũ hiển thị ngôn ngữ gốc và có nút xử lý lại với ước tính. Đổi model chat ở đầu màn hình; lựa chọn được lưu riêng cho sách. Đổi model phân tích hoặc tập trang cần xác nhận lại ước tính.
6. Nếu xử lý bị ngắt, dùng **Tiếp tục** hoặc thử lại chương lỗi. Lịch sử chat, trang đang đọc, model và lựa chọn trang được giữ khi mở lại. Thẻ đang mở và độ rộng hai ngăn được lưu trong trình duyệt.
7. Trong **Chương**, mở **Kiểm tra mức hiểu** để trả lời cùng câu hỏi nhiều lần hoặc **Nhớ lại tự do** để tự viết những gì còn nhớ khi phần tóm tắt và ý chính đang ẩn. Sau khi chấm, đối chiếu từng ý với trang PDF. Mở **Cần luyện lại** để xem câu/chương chưa vững và mục đến hạn ôn sau đúng 3 ngày theo giờ địa phương. **Đã vững, thôi nhắc** tạm bỏ một mục khỏi danh sách đến hạn; có thể bật lại, và một lượt làm chưa đạt cũng tự bật lại. Lượt chấm hoặc nhớ lại tự do hợp lệ thường dùng một yêu cầu Haiku; cơ chế sửa phản hồi JSON lỗi có thể gọi thêm và mọi lời gọi đều tính vào ngân sách API. Tạo lại câu hỏi dùng quy trình ước tính riêng.
8. Nếu chương có **Câu hỏi của sách**, mở danh sách và làm trực tiếp các câu được in trong PDF. Chip cạnh câu hỏi mở trang in câu đó; sau khi chấm, đáp án của sách và chip mở đoạn nguồn ở trang đáp án mới hiện ra. Chương và bài đang làm vẫn mở khi bạn dùng chip để đối chiếu trang nguồn. Có thể trả lời lại, lưu bài làm chưa đạt vào **Ghi chú**, và ôn lại theo cùng quy tắc 3 ngày. Số câu hiện cạnh tên danh sách; chương không có cặp câu hỏi–đáp án hợp lệ sẽ không hiện mục này.
9. Để **Mổ xẻ ví dụ**, chọn một đoạn trên trang PDF đã cho AI đọc rồi bấm **Mổ xẻ**, hoặc mở thẻ **Chương → Mổ xẻ một ví dụ** và chọn một gợi ý. Xem ước tính và xác nhận trước khi tạo phiên. Trả lời từng bước, xem nhận xét và đoạn nguồn sau mỗi lần trả lời; chip trang mở và tô sáng PDF. Sau bước cuối, danh sách khái niệm nền tảng được lưu cùng phiên. Có thể mở lại phiên hoặc trả lời lại một bước.

Dùng bàn phím: Tab tới vùng trang PDF rồi dùng ←/→ để đổi trang; Tab tới các thẻ học và dùng ←/→ để chuyển thẻ. Thanh chia hai ngăn dùng ←/→ để chỉnh từng bước, Home/End để tới giới hạn. Khi ngăn học hẹp, danh sách sáu thẻ cuộn ngang và thẻ đang focus vẫn tới được bằng phím mũi tên.

Sau khi Claude hoàn tất câu trả lời chat, ứng dụng kiểm tra lại các trích dẫn: nó có thể thêm trang chứa một đoạn chép nguyên văn dài, duy nhất, hoặc mở rộng chip sang trang kế khi phần đầu trang khớp với câu hay danh sách đang dẫn. Kiểm tra này chỉ dùng những trang đã cho phép, không sửa câu trả lời và không chứng minh rằng mọi nhận định đều đúng với sách.

Một phiên mổ xẻ dùng một lượt tạo có trích dẫn bằng Sonnet 5.5 và tối đa bốn lượt kiểm tra hỗ trợ bằng Haiku 5.5. Mỗi bước không có nguồn hợp lệ hoặc không qua kiểm tra hỗ trợ bị loại; nếu còn dưới hai bước thì không lưu phiên. Chấm câu trả lời dùng Haiku, cho phép trả lời lại. Phiên cũ được giữ nhưng không dùng để trả lời tiếp khi ngôn ngữ hoặc tập trang thay đổi; trích dẫn của tập trang cũ bị ẩn. Ước tính minh họa cho chương khoảng 5.000–10.000 token là **khoảng USD 0,06–0,07 mỗi phiên tạo** theo giá cấu hình và giới hạn đầu ra thực tế 4.096 token của lượt Sonnet, chưa gồm các lượt chấm. Trước khi gọi, app hiện riêng chi phí thường gặp ước tính cho một lượt tạo và bốn lượt kiểm tra nguồn, cùng trần dự phòng xét ngân sách cho sửa JSON và thử lại; mức giữ tạm này có thể cao hơn chi phí thực tế. Đây là ước tính, chưa phải chi phí hay chất lượng đo bằng model thật trong tính năng này. Không có flashcard hay xuất bài; quy tắc ôn lại 3 ngày hiện chỉ áp dụng cho quiz và nhớ lại tự do.

Sách đã lưu trước khi cải thiện bố cục mã vẫn dùng văn bản trang và chỉ mục cũ. Để lấy văn bản mới, mở **Cài đặt → Xử lý lại sách đang mở**, xem ước tính rồi xác nhận **Xử lý lại**; có thể giữ nguyên model. Thao tác này đọc lại PDF, lập lại chỉ mục và tạo lại bản đồ học. Các lượt gọi model có thể phát sinh chi phí API; kết quả cache phù hợp có thể được dùng lại. Không có chuyển đổi tự động cho sách cũ.

PDF gốc nằm trong `data/books/` theo SHA-256. Sách trùng nội dung mở lại bản cũ và chat cũ. SQLite nằm ở `data/app.db`; migration tạo bản sao lưu trước khi đổi schema. `backend/.env`, `data/` và PDF đều bị Git bỏ qua.

Nút **Xoá** trong thư viện xoá bản sao PDF, bản đồ học, chat và ghi chú của sách khỏi ứng dụng sau khi bạn xác nhận. PDF gốc ở vị trí bạn đã chọn không bị xoá. Ứng dụng chờ lượt phân tích hoặc chat đang chạy kết thúc trước khi xoá; lịch sử chi phí và cache model được giữ lại.

## Sao lưu và khôi phục

Chạy lệnh sau để tạo bản sao SQLite nhất quán của chat, ghi chú và tô sáng:

```sh
.venv/bin/python scripts/backup-study-data.py
```

Bản sao mặc định nằm trong `~/Documents/Book Keeper Backups`. Có thể đặt `BOOK_KEEPER_BACKUP_DIR` để đổi thư mục và `BOOK_KEEPER_BACKUP_KEEP` để đổi số bản được giữ (mặc định 5). Dùng `--dry-run` để xem trước tệp sẽ tạo và xoá. Sau khi xác minh bản sao, lệnh cũng chỉ giữ ba bản migration `app.db.bak-NNN` mới nhất trong `data/`.

Để khôi phục, thoát hẳn app, cất riêng `data/app.db` cùng `data/app.db-wal` và `data/app.db-shm` nếu có, sao chép bản sao đã chọn vào `data/app.db`, rồi mở lại app. Bản sao SQLite không chứa PDF; giữ riêng `data/books/` nếu cần khôi phục thư viện.

## Model và giới hạn

Ứng dụng hỗ trợ Anthropic và OpenAI. Model thiếu khóa bị vô hiệu; trạng thái chỉ cho biết khóa đã đặt hay chưa. `MAX_SPEND_USD` là giới hạn chung cho tổng chi phí API được ghi trong `llm_calls`. **Cài đặt → Ngân sách API** hiển thị số đã tính vào giới hạn trong toàn bộ lịch sử, mức trần và phần còn tối đa; tổng này không tự đặt lại và có thể gồm chi phí ước tính của lượt lỗi. Lượt đang chạy có thể tạm giữ thêm ngân sách. Nếu dự phòng của yêu cầu mới vượt phần còn lại, ứng dụng từ chối trước khi gọi. Số tiền trước khi xử lý là **ước tính**; ledger ghi provider, nhánh, token đầu vào, ghi/đọc cache, chi phí tính từ mức giá cấu hình và thời gian tới chữ đầu tiên. Giá API có thể thay đổi. Các mức effort Anthropic và OpenAI nằm trong `.env`; OpenAI Fast mode dùng mức giá gấp đôi khi được bật.

Nội dung của các trang đã chọn được gửi tới nhà cung cấp đang chọn để phân tích hoặc trả lời; nhánh cả sách `whole` gửi tất cả trang đã chọn tới Anthropic, còn `select` gửi trang thuộc chương được chọn hoặc dùng fallback khi cần. Khi chat, nội dung ghi chú cá nhân đã lưu trên những trang có trong ngữ cảnh trả lời cũng có thể được gửi tới nhà cung cấp API đang chọn; ghi chú không phải văn bản sách và không được dùng làm nguồn trích dẫn. Theo [chính sách dữ liệu API của OpenAI](https://developers.openai.com/api/docs/guides/your-data), dữ liệu API mặc định không dùng để huấn luyện; log theo dõi lạm dụng có thể giữ nội dung tối đa 30 ngày, trừ trường hợp cần giữ lâu hơn theo quy định hoặc để bảo vệ dịch vụ. Theo [tài liệu lưu giữ dữ liệu API của Anthropic](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention), nội dung hội thoại API mặc định không được giữ lại, ngoại trừ các model thuộc diện lưu 30 ngày; dữ liệu được giữ không dùng huấn luyện nếu không có sự cho phép rõ ràng. Hãy xem chính sách hiện hành trước khi dùng sách riêng tư. Trang bị loại không vào tài liệu gửi cho model, chỉ mục hay trích dẫn hợp lệ. Chat cũ vẫn hiển thị nhưng không được dùng làm ngữ cảnh sau khi đổi tập trang.

PDF scan chỉ có ảnh được cảnh báo; MVP không có OCR. Ứng dụng không dịch sách, không làm việc trên nhiều sách cùng một câu hỏi, và chưa đo hiệu năng ở 1000 trang. Nếu không có khóa của bất kỳ nhà cung cấp nào, bạn vẫn đọc được PDF đã có trong thư viện nhưng chưa thể phân tích hoặc chat thật. [evidence.md](plans/book-study-mvp/evidence.md) phân biệt phép đo Luna/Haiku thật trên PDF 244 trang với kiểm thử FakeProvider và những điều chưa đo.

## Số đo và ước tính

**Demo kiểm tra mức hiểu (v8):** trong thẻ Chương, mở một chương và chọn **Kiểm tra mức hiểu**. Ứng dụng hiện ước tính cho ba mức recall / explain / apply bằng Claude Sonnet 5.5, gồm tối đa hai lượt thử lại khi câu trích dẫn trùng đoạn đã giữ. Câu sau được nhắc tránh những ý và đoạn trích đã dùng; câu trùng vị trí ký tự sẽ được thử lại một lần rồi loại nếu vẫn trùng. Chỉ câu có trích dẫn Citations API từ trang đã chọn của chương và qua kiểm tra hỗ trợ mới được giữ; vì vậy có thể hiện dưới ba câu, kèm số bị loại. Câu hỏi và tiến độ được lưu riêng khỏi chat. Sau khi bạn nhập câu trả lời, Claude Haiku 5.5 chấm `correct` / `partly` / `not yet`, đưa phản hồi ngắn và có thể hỏi một câu tiếp theo; đoạn nguồn có thể nhấp để mở và tô sáng trên PDF. Câu `partly` hoặc `not yet` có thể lưu vào Ghi chú. Chỉ nút **Tạo lại** mới tạo bộ mới; đổi ngôn ngữ hoặc tập trang làm bộ cũ cần tạo lại. Đây là bài tập gợi nhớ **đánh giá định tính**, không phải điểm số đã được kiểm định. [Model ID](https://platform.claude.com/docs/en/models/sonnet-5-5/overview) và [giá Sonnet](https://platform.claude.com/docs/en/about-claude/pricing) được đối chiếu ngày 2026-10-10; mức input / cache write 5 phút / cache write 1 giờ / cache read / output lần lượt là USD 2 / 2.50 / 4 / 0.10 / 10 mỗi triệu token.

**Chi phí tạo câu hỏi — [Đo], 2026-10-12:** Tạo lại bài kiểm tra của sáu chương *Think Python 2e* bằng model thật, trên dữ liệu đánh giá tách riêng: tổng **USD 0,2336**, so với **USD 0,4444** trước khi dùng cache chương (giảm 47%). Ở cả sáu chương, lượt tạo đầu ghi cache và hai lượt sau đọc cache. Tổng "chi phí thường gặp" hiển thị trước khi tạo là USD 0,3184, khoảng 1,4 lần chi phí thật; con số ước tính duy nhất trước đây khoảng 3 lần. Giữ được 14/18 câu (hai lần đo trước: 15/18). Một chương tiếng Việt bị loại cả ba câu trong lần đo này và giữ 1/3 khi tạo lại; hai lý do quan sát được là câu trả lời cần hai đoạn nguồn và model viết thẻ trích dẫn vào trong văn bản. Mẫu chỉ có sáu chương của một cuốn sách.

Trước khi tạo câu hỏi, app hiện **chi phí thường gặp (ước tính)** cho ba lượt tạo không thử lại, ba lượt kiểm tra nguồn và cache ghi một lần/đọc hai lần nếu đủ điều kiện; **trần chi phí dự phòng** dùng để xét ngân sách cho các lượt có thể thử lại và không giả định cache hit. Khi phần prompt ổn định đến hết tài liệu chương đạt tối thiểu 512 token theo [quy tắc prompt cache của Anthropic](https://platform.claude.com/docs/en/build-with-claude/prompt-caching), tài liệu được đánh dấu cache 5 phút trong từng lượt tạo; phần ngắn hơn vẫn gửi như trước. Hai số này không phải chi phí đã đo; ledger tính chi phí theo token ghi/đọc cache mà provider thực báo.

**Luyện nhớ lại (active recall):** Một câu hỏi có thể chấm lại mà không tạo lại bộ câu hỏi; mỗi lượt và câu hỏi thêm của lượt đó được lưu riêng. Nhớ lại tự do so câu bạn viết chỉ với các ý chính đã lưu và trích dẫn hợp lệ của chương, không gửi thêm trang PDF. Kết quả `recalled` / `partly` / `missed` và câu mâu thuẫn là nhận xét của model, cần kiểm tra lại ở trang nguồn. Mốc ôn cố định là 3 ngày; không có khoảng cách tăng dần, thuật toán lập lịch, thông báo, flashcard hoặc xuất dữ liệu. Chi phí Haiku mỗi lượt tùy số token thực tế; với **ví dụ giả định** 1.000 token đầu vào và 300 token đầu ra, mức giá cấu hình USD 0,10 / 0,50 mỗi triệu token cho ra **ước tính USD 0,00025/lượt**. Đây không phải phép đo chi phí thực tế; ledger trong Cài đặt ghi mức tính từ usage của từng lượt.

**Câu hỏi in trong sách:** Bộ tìm kiếm chạy trên chữ của các trang đã chọn, không gọi model để tạo câu hỏi. Nó nhận các mục đánh số dưới tiêu đề tiếng Anh `Practice Questions` hoặc `Review Questions` và đáp án đánh số theo `Chapter N` trong mục như `Answers to the Practice Questions` hoặc `Practice Question Answers`. Chỉ cặp có cả câu hỏi và đáp án trên trang được chọn mới hiện. Câu hỏi không đánh số, đáp án chỉ ở website riêng, answer key không có tiêu đề/chia chương phù hợp, hoặc PDF chỉ là ảnh có thể không được nhận ra; ứng dụng không có OCR. Mỗi lượt chấm dùng luồng Haiku, ghi chi phí vào ngân sách API. Với **ví dụ giả định** 1.000 token đầu vào và 300 token đầu ra ở mức giá cấu hình nêu trên, **ước tính USD 0,00025/lượt chấm**; đây không phải chi phí đã đo của câu hỏi sách và lượt sửa JSON lỗi có thể phát sinh thêm lời gọi.

**Ngôn ngữ hiện hành (v7):** giao diện và kết quả AI mới mặc định dùng tiếng Việt; có thể chọn tiếng Anh để quay demo luận văn. Tiếng Nhật đã rời khỏi ứng dụng; bộ câu hỏi và kết quả JA cũ chỉ còn là [bằng chứng lịch sử](plans/book-study-mvp/evidence.md). Bản đồ học đã tạo giữ ngôn ngữ cũ cho tới khi được xử lý lại.

**Quyết định nhánh cả sách — [Đo], 2026-10-10:** `BOOK_BRANCH_MODE=select` là mặc định cho cả VI và EN. Trên *Think Python 2e* (PDF 244 trang), mỗi ngôn ngữ có bộ gộp 30 câu, gồm **16 câu cả sách có đáp án**. `select` chọn 3–5 chương trước khi gửi trang làm nguồn trích. Cả hai ngôn ngữ đều đạt điều kiện đã định: strict precision phạm vi sách không giảm và chi phí mỗi câu phạm vi sách giảm. Có thể đặt `BOOK_BRANCH_MODE=whole` để gửi toàn bộ trang đã chọn với cache một giờ. [Bảng kết quả và giới hạn](plans/book-study-mvp/evidence.md) ghi phép đo từ API Haiku thật; các lượt `whole` và `select` chạy ở thời điểm khác nhau, không phải A/B đồng thời.

| Haiku thật, 30 câu/ngôn ngữ | EN `whole` | EN `select` | VI `whole` | VI `select` |
|---|---:|---:|---:|---:|
| Strict precision, 16 câu cả sách có đáp án | 83/133 = 0,624 | 89/142 = 0,627 | 72/128 = 0,5625 | 87/147 = 0,592 |
| Chi phí mỗi câu phạm vi sách, gồm 1 câu không có đáp án (USD) | 0,044112 | 0,006638 | 0,032561 | 0,007771 |

Ở VI, precision cho phép lệch một trang (±1) **giảm từ 0,797 xuống 0,741** với `select`; question hit toàn bộ giảm **29/29 → 28/29**, và TTFT p50 ở câu cả sách tăng **3.710 → 4.621 ms**, chưa tính thời gian chọn chương. Một câu đã fallback sang `whole`. EN cũng giảm nhẹ precision tổng thể dù strict phạm vi sách tăng. Đây là các hạn chế quan trọng dù điều kiện đổi mặc định dựa vào strict precision phạm vi sách và chi phí đã đạt. Các bộ câu hỏi gốc do Codex soạn, bản dịch VI do Codex viết, **chưa được người dùng duyệt**. Trang kỳ vọng có thể bỏ sót trang liên quan, và trích đúng trang không chứng minh mọi ý trong câu trả lời. So sánh lịch sử v6 giữa Luna EN và Haiku EN `whole` cũng cho thấy strict precision cả sách **29/45 = 0,644 Luna so với 83/133 = 0,624 Haiku** và chi phí gộp mỗi câu **USD 0,001373 so với 0,025370**; phép so này đổi cả model lẫn cách trả lời. Ước tính cho sách 450 trang trong [kịch bản video](docs/video-script-hybrid-answering.md) là kịch bản riêng của `whole`, chưa được đo trên sách đó.

**Mở rộng phép đo — [Đo], 2026-10-11:** Haiku thật trả lời 92 câu thuộc sáu bộ trên *Think Python 2e* và *Automate the Boring Stuff* với nhánh `select`. Strict precision trang ở câu phạm vi sách của bộ chính EN là **40,0% / 37,0%**, VI là **35,5% / 54,3%** (Think Python / Automate); số này chỉ đo trùng trang với đáp án ngắn. Phép chấm hỗ trợ v1 trên 542 cặp khối chữ–đoạn trích không đáng dùng làm tỉ lệ đúng: kiểm toán mù 40 cặp chỉ đồng ý **19/40** nhãn, và chỉ **4/24** nhãn phủ định trong mẫu là thiếu hỗ trợ thật. Ước tính khoảng **2%** trích dẫn chưa chứa đủ ý từ mẫu này còn rất bất định.

Sonnet đã chấm lại **624 câu** chứa các khối trích dẫn, dùng mọi đoạn nguồn được dẫn trong từng câu. Bảng sau là tỉ lệ `supported / partly / unsupported` **do LLM chấm**, không phải tỉ lệ đúng đã được người xác nhận. Kiểm toán mù 40 câu của Claude (một người chấm, 2026-10-12) khớp nhãn này ở **27/40**: cả 19 câu `supported` và 2 câu `unsupported` trong mẫu đều khớp; trong 19 câu `partly`, 12 câu thực ra được đoạn trích chứng minh đủ (model chấm trừ điểm vì lời dẫn như "Chương 19…"), 6 câu thêm một chi tiết nhỏ không có trong đoạn trích, 1 câu trích nhầm đoạn kế bên. Ước tính thô từ mẫu: khoảng **3%** câu có phần không được đoạn trích chứng minh, dưới **1%** sai hẳn đoạn. Hai phiên bản có đơn vị đo khác nhau; không đọc chênh lệch v1→v2 như mức cải thiện của ứng dụng.

| Bộ câu hỏi | Tất cả câu v2 | Câu phạm vi sách v2 |
|---|---:|---:|
| Think Python EN | 90,8 / 8,4 / 0,8% | 86,7 / 13,3 / 0,0% |
| Automate EN | 98,9 / 1,1 / 0,0% | 100,0 / 0,0 / 0,0% |
| Think Python VI | 85,8 / 14,2 / 0,0% | 75,0 / 25,0 / 0,0% |
| Automate VI | 97,2 / 2,8 / 0,0% | 94,0 / 6,0 / 0,0% |
| Think Python extra EN | 90,8 / 8,2 / 1,0% | 90,8 / 8,2 / 1,0% |
| Think Python extra VI | 89,7 / 10,3 / 0,0% | 89,7 / 10,3 / 0,0% |

Tạo lại quiz thật trên sáu chương Think Python giữ **15/18** câu. Trong 45 câu trả lời mẫu do Claude soạn, Haiku chấm khớp **44/45** và lệch không quá một mức ở **45/45**; bộ này chỉ gồm một sách và đáp án được viết rõ ràng. Chi phí chấm lại v2 là **USD 1,301206**; toàn bộ phần tăng ledger cô lập từ đầu tác vụ là **USD 3,4602644**, gồm Stage 2 và lượt chấm quiz. [Bảng đầy đủ, chi phí và giới hạn](plans/eval-breadth/evidence.md).

## Kiểm tra

```sh
PYTHONPATH=backend .venv/bin/python -m pytest -q backend/tests
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend run test:e2e
python3 scripts/webkit-smoke.py
```

Backend tests đặt `DATA_DIR` trong thư mục tạm và chặn mở `data/` của repo. Browser tests lưu ảnh trong thư mục kết quả Playwright; chỉ đặt `EVIDENCE_SCREENSHOTS=1` khi muốn cập nhật ảnh trong `plans/`. `BRAND_SCREENSHOTS=1` vẫn là bí danh của cờ này. Các script đánh giá gọi model thật yêu cầu đặt rõ `DATA_DIR=./data/real-verification`. Chế độ giả lập của `scripts/evaluate_quiz_grading.py` dùng DB tạm và ghi kết quả mặc định vào thư mục tạm của hệ điều hành; dùng `--output` để chọn nơi giữ kết quả.

Trên macOS, `python3 scripts/webkit-smoke.py` build frontend, biên dịch runner Swift, chạy server thử nghiệm với dữ liệu tạm trên một cổng trống và mở sách fixture trong `WKWebView` không hiện cửa sổ. Lệnh trả lỗi nếu JavaScript báo lỗi, khung đọc hiện thông báo lỗi hoặc lớp chữ PDF không có nội dung. Server thử nghiệm dùng model giả lập, không gọi model thật.
