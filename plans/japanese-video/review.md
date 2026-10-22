# Review độc lập nội dung video tiếng Nhật

Ngày: 2026-10-12 (Asia/Tokyo).

Kết luận: không phát hiện lỗi **blocking** trong bản lời dẫn đã đọc. Có **4 important** cần xử lý hoặc xác nhận trong bản cuối và **3 informational**; mục đồng bộ tài liệu đã được xử lý trong lúc review. Đây là kết quả review nội dung; chưa phải nghiệm thu bản video cuối.

## Phạm vi và bằng chứng

- Đã đọc đầy đủ [narration-ja.json](../../video-japanese/narration-ja.json), [README](../../README.md), [kịch bản nguồn](../../docs/video-script-hybrid-answering.md) và [plan](plan.md). Vị trí dòng bên dưới thuộc bản được review; dùng thêm scene/cue để tìm sau khi chỉnh sửa.
- Đối chiếu tĩnh mã nguồn chọn chương, fallback, trích dẫn và lịch ôn tập; đọc bằng chứng API đã lưu. Không khởi chạy app, browser test, TTS hay lời gọi model; không đọc dữ liệu riêng hoặc khóa API.
- Đã xem bốn ảnh nguồn trong `video-japanese/public/images/`. Đây là kiểm tra ảnh đầu vào, không phải kiểm tra khung hình cuối, cỡ phụ đề hay âm thanh.
- Bản đang đọc có 7 cảnh, 31 câu. Nội dung từng câu trong SRT và `src/timing.json` khớp chính xác JSON lời dẫn. Timeline đã lưu dài 192,167 giây; chưa xác nhận bằng cách xem/nghe video xuất cuối. Sửa lời dẫn sẽ cần tạo lại audio, timing và phụ đề.
- Reviewer chỉ tạo tệp `plans/japanese-video/review.md`. Agent chính tiếp tục sở hữu phần hình, âm thanh và mọi thay đổi triển khai.

Snapshot SHA-256 của các tệp được yêu cầu:

| Tệp | SHA-256 |
|---|---|
| `video-japanese/narration-ja.json` | `3cf94dd9d1ab482345379afac601b1d5540320e90dd75fc3528c3b58b278c81e` |
| `README.md` | `5e6908be43960248592d012113742d86605d8db133455a0db2b41dea765206ca` |
| `docs/video-script-hybrid-answering.md` | `d597916f0facab05618c1c7023801a22684b414f2f37b7823f4efc081e230daa` |
| `plans/japanese-video/plan.md` | `63ea3b8fa04da83641b5142f9062329b58bb30721c9241d84d96507949482fbb` |

Khi kiểm tra lại trước khi kết thúc, JSON lời dẫn, README và plan vẫn khớp snapshot. Tài liệu `docs/video-script-hybrid-answering.md` đã được bổ sung liên kết tới bản Nhật; hash mới là `65c96743cb42e5651c372ceb6c3c46c4b6327b57f2486f2b54e1b1098b956ab1`. Reviewer đã đọc phần cập nhật và [bản Nhật mới](../../docs/video-script-ja.md); trạng thái informational 2 được điều chỉnh bên dưới. Các dẫn số dòng của kịch bản cũ ở phần finding vẫn theo snapshot ban đầu.

## Blocking

Không có finding thuộc mức này trong phạm vi nội dung đã kiểm tra. Các giới hạn về render, phát âm và độ rõ của phụ đề là phần kiểm chứng còn lại của agent chính, không được suy ra là đã đạt từ review này.

## Important

### 1. Giới hạn cách giải thích hai nhánh vào cấu hình mặc định và các trang đã cho phép

**Vị trí:** `narration-ja.json:45–49`, scene `routing`; dòng 57, `result.cues[0]`.

Lời dẫn hiện nói mọi câu hỏi cả sách đều chọn chương rồi dùng toàn bộ phần thân của các chương đó. Đây là đường chuẩn của Haiku khi cấu hình `select`; không phải hành vi chung của mọi model hoặc mọi tình huống. `whole` có thể được cấu hình riêng; chọn chương lỗi hoặc ngữ cảnh quá lớn có thể chuyển sang toàn bộ trang đã cho phép hoặc tìm đoạn. Cụm 「本のすべて」 ở cảnh kết quả cũng dễ khiến người xem hiểu rằng phép so sánh gửi cả những trang đã loại.

**Bằng chứng:** README dòng 44, 75, 89; `backend/app/chat_service.py:93–98` chỉ đi vào luồng này cho Haiku; `backend/app/chat_claude.py:56–83,125–154` có lựa chọn cấu hình và fallback. Giải thích đơn giản vẫn có thể đúng mà không đọc tên biến hoặc ngưỡng token.

**Câu thay thế đề xuất:**

- `routing.cues[0]`: 「Claudeを使う標準設定では、質問に合わせて、参照する範囲を変えます。」
- `routing.cues[2]`: 「複数の章にまたがる質問では、保存された要約を手がかりに、関係する章を選びます。」
- `routing.cues[3]`: 「選んだ章のうち、利用者が許可したページを使って回答します。」
- Thay hoặc nối cue cuối bằng hai câu ngắn: 「章を選べないときなどは、別の方法で関連する文章を探す場合もあります。どの方法でも、出典は許可されたページの中から探します。」
- `result.cues[0]`: 「許可したページを毎回すべて送る方法と、関連する章に絞る方法を比べました。」

Đây là mô tả đường chính và ngoại lệ ở mức khái quát; không cần thêm nút chọn nhánh vào hình app hoặc một sơ đồ fallback chi tiết.

### 2. Kết quả giảm chi phí cần đi cùng phạm vi phép so sánh và hạn chế thực sự đã quan sát

**Vị trí:** `narration-ja.json:54–61`, scene `result`, đặc biệt 「今回のテストでは」 và 「同じ結果になるとは限りません」.

Nhận định chi phí thấp hơn có bằng chứng. Tuy nhiên, 「今回のテスト」 không cho biết đang dẫn phép so sánh `whole/select` trên một sách, và lời cảnh báo chung chưa phản ánh việc một số chỉ số tìm/trích nguồn thực tế đã giảm. Không cần đưa số liệu vào video, nhưng người nghe nên biết kết quả không đồng nghĩa chất lượng tốt hơn toàn diện. Các lượt mở rộng sang hai sách trong README không phải là phép A/B `whole/select` mới.

**Bằng chứng:** README dòng 89–98; kịch bản nguồn dòng 61–69, 81–83. So sánh dùng *Think Python 2e*, câu hỏi EN/VI, chạy ở các thời điểm khác nhau; đây không phải đánh giá khả năng trả lời tiếng Nhật. Các bộ câu hỏi chưa được người dùng duyệt.

**Câu thay thế đề xuất cho cue nói về kết quả và giới hạn:**

> 一冊の英語の本を使った比較では、先に関連する章を選ぶ方法で、回答にかかる費用を抑えられました。
>
> ただし、出典をうまく示せたかを見る評価では、結果が悪くなった項目もあります。
>
> 限られた条件での比較なので、ほかの本や質問でも同じ結果になるとは限りません。

Giữ hai câu hiện có về việc trích dẫn không bảo đảm mọi ý đều đúng và cần kiểm tra nguyên văn. Có thể đổi heading thành 「関連する章に絞ると、\n費用はどう変わる？」 để trình bày phép kiểm tra thay vì lời hứa tổng quát. Không thêm bảng, phần trăm, token hoặc số câu vào phụ đề.

### 3. Bước mở PDF bỏ sót điều kiện có lớp chữ

**Vị trí:** `narration-ja.json:13,22`, `intro.cues[2]` và `pages.cues[0]`.

「PDFを開き」 đứng riêng làm cách dùng có vẻ áp dụng cho cả bản scan. App học từ PDF tiếng Anh có lớp chữ và không có OCR; đây là điều kiện đầu vào quan trọng hơn các chi tiết triển khai, nên đáng nói một lần bằng ngôn ngữ thông thường.

**Bằng chứng:** README dòng 5, 77; các ảnh đang dùng đều minh họa PDF có chữ chọn được.

**Câu thay thế đề xuất cho `pages.cues[0]`:**

> 最初に、文字を選択できる英語のPDFを開きます。次に、AIに読ませるページを選びます。

Nếu cần nêu giới hạn rõ hơn, thêm một câu ngắn:

> 画像だけのスキャンPDFには、対応していません。

Giữ câu hiện có về việc nội dung được gửi tới dịch vụ AI; câu đó tránh gây hiểu nhầm rằng toàn bộ xử lý diễn ra trên máy Mac.

### 4. Khi dùng ảnh thư viện và mổ xẻ ví dụ, cần nhận diện chúng là dữ liệu kiểm thử riêng với quiz thật

**Vị trí:** `narration-ja.json:69–73`, scene `practice`; `public/images/library.png` và `public/images/deconstruct.png` nếu được đưa vào bản dựng.

Ảnh thư viện hiển thị `brand-fixture`, bốn trang và chi phí `$0.0000`. Ảnh mổ xẻ hiển thị `deconstruct-flow`, model `fake-a` và văn bản lặp về “Alpha”. Đây là cảnh kiểm thử; tên kỹ thuật trong ảnh không phải lời giải thích đủ rõ cho khán giả. Câu 「例題を一歩ずつたどり…」 chưa nói tới nguồn ảnh này. Nhãn sample ở cảnh citation chỉ giải thích cảnh citation, không tự áp dụng cho một ảnh khác xuất hiện về sau.

**Bằng chứng:** xem trực tiếp hai PNG; `frontend/tests/brand-theme.spec.ts:25–30,39–46`, `frontend/tests/deconstruct-flow.spec.ts:13–24,93–123`; README dòng 51 phân biệt tính năng mổ xẻ đã triển khai với chất lượng chưa được đo bằng model thật. Plan dòng 13 yêu cầu nhận diện cảnh từ test-provider.

**Đề xuất trong lời dẫn/phụ đề, không sửa chữ bên trong app:**

- Khi hiện thư viện fixture: 「操作説明用のサンプル画面です。」
- Khi chuyển riêng sang ảnh mổ xẻ: 「例題を一歩ずつたどる機能もあります。ここでは、操作説明用のサンプルを使っています。」
- Nhãn nguồn ngắn đi cùng phụ đề cảnh mổ xẻ: 「操作説明用サンプル（テスト用AI）」.
- Khi hiện quiz thật, nếu cần giải thích nguồn: 「こちらは、以前の検証で保存した、実際のAIの回答と評価です。」

Không áp dụng nhãn “test-provider” cho ảnh quiz. Không dùng `$0.0000` của thư viện fixture để minh họa chi phí sử dụng thật. Đây là yêu cầu với bản dựng cuối nếu dùng các ảnh này; review chưa quan sát nhãn của bản dựng mà agent chính đang làm.

Cập nhật lúc kết thúc: `docs/video-script-ja.md:117–119` đã phân biệt đúng citation sample, quiz API thật trước đây và mổ xẻ trên sách kiểm thử. Yêu cầu còn lại của mục này là thể hiện sự phân biệt đó rõ ràng ở chính cảnh video; không coi đây là lỗi phân loại nguồn trong tài liệu mới.

## Informational

### 1. Một số cách nói tiếng Nhật có thể tự nhiên và cụ thể hơn

Phần lớn lời dẫn hiện tại tự nhiên, ngắn và dễ hiểu. Những thay thế dưới đây là chỉnh biên tập; không cần viết lại toàn bộ kịch bản.

| Vị trí | Bản hiện tại | Đề xuất |
|---|---|---|
| `intro.heading`, dòng 8 | 答えの先に、\n本の根拠を。 | 答えの根拠を、\n原文で確かめる。 |
| `intro.cues[0]`, dòng 11 | 英語の本を読んでいて、内容は分かっても、説明しようとすると難しい。 | 英語の本を読んで、内容は分かったつもりでも、うまく説明できないことがあります。 |
| `pages.cues[1]`, dòng 23 | たとえば、今勉強したい章だけを、対象にできます。 | たとえば、今勉強したい章だけを選べます。 |
| `practice.cues[3]`, dòng 72 | 復習の対象は、三日後の一覧で確認できます。 | まだ十分に答えられない項目は、すぐに復習できます。ほかの項目も、最後に取り組んだ三日後に、復習一覧に表示されます。 |

「三日後の一覧」 nghe như một danh sách riêng của ngày tương lai. Thực tế có nhóm chưa vững hiện ngay và nhóm đến hạn sau ba ngày tính từ lượt làm gần nhất, với khả năng tắt nhắc từng mục. Bản đề xuất nói về luồng thông thường khi chưa tắt nhắc. Nếu cần rút gọn, dùng 「復習一覧で、苦手な項目や、三日後に復習する項目を確認できます。」; không đổi thành “gửi thông báo sau ba ngày”.

**Bằng chứng:** README dòng 47, 83; `backend/app/practice.py:12–21,36–44,55–63,79–94`; `frontend/src/components/PracticeView.tsx:60–75`.

### 2. Đã xử lý trong lúc review: phân biệt kịch bản Việt cũ với nguồn lời dẫn Nhật

**Vị trí:** `docs/video-script-hybrid-answering.md:3,50–69,75`; `plans/japanese-video/plan.md:7,19–23`.

Ở lần đọc đầu, tài liệu nguồn vẫn tự nhận “Lời thoại: tiếng Việt” và hướng dẫn hiện bảng benchmark dày. Lần đọc lại xác nhận `docs/video-script-hybrid-answering.md:3` đã trỏ tới bản Nhật hiện hành và đánh dấu phần Việt là tài liệu đối chiếu. `docs/video-script-ja.md:5–9` ghi rõ cách giải thích ít số liệu, app tiếng Anh và JSON là nguồn chỉnh sửa. Điểm này đã được giải quyết; không cần đưa bảng trở lại video.

Nếu cần gộp mô tả phiên bản thành một đoạn tiếng Nhật, có thể dùng:

> ナレーション・字幕：日本語。デモ画面：英語。詳しい評価数値は参考資料に掲載し、この動画では使い方と仕組み、主な限界を紹介します。

Không đổi UI sang tiếng Nhật: README dòng 45, 87 chỉ hỗ trợ VI/EN hiện hành. Không dùng ảnh JA lịch sử để thay ảnh EN. Chữ Nhật thuộc lời dẫn, phụ đề và chú thích của video, không được làm thành nhãn giả bên trong app.

### 3. Giữ cách nói có điều kiện về highlight và phân biệt số trang nếu minh họa chip

**Vị trí:** `narration-ja.json:34–35`, scene `citation`.

「引用された文章が見つかれば」 đã chính xác: nhấp dẫn nguồn mở trang, còn highlight phụ thuộc khớp lớp chữ. Không cần hứa highlight luôn thành công. Nếu muốn làm rõ tình huống không khớp bằng một câu, dùng:

> 該当する文章が見つからない場合も、引用先のページは開けます。

Ảnh có `p. 1 (PDF 23)`, nên nếu phóng to chip, có thể giải thích ngắn 「本に印刷されたページ番号と、PDFのページ番号は異なることがあります。」; không bắt buộc thêm nếu hình không tập trung vào hai con số.

**Bằng chứng:** README dòng 5, 44; `frontend/src/components/PdfReader.tsx:216–231`. Đây là bổ sung khả năng hiểu, không phải lỗi của câu hiện tại.

## Các điểm đã đạt và cần giữ

- Tất cả 31 cue là tiếng Nhật, với tên sản phẩm/chữ viết tắt thông dụng. Không có câu yêu cầu chuyển app sang tiếng Nhật. Bốn ảnh đầu vào được xem đều là giao diện tiếng Anh.
- JSON không đọc thống kê chi tiết, không hứa chất lượng câu trả lời hoàn hảo, không khẳng định học tốt hơn đã được đo. Lời kết nói về mục tiêu học tập là phù hợp.
- `citation.png` khớp byte với `plans/book-study-mvp/screenshots/v7-en-workspace-citation-fake-provider.png`. Ảnh có nhãn “FakeProvider · Injected synthetic citation” và lời dẫn hiện tại đã gọi đáp án là sample. Giữ nhãn đọc được khi cắt/phóng ảnh; không mô tả đây là lượt Haiku thật.
- `quiz.png` khớp byte với `plans/book-study-mvp/screenshots/v8-en-quiz-real-sonnet-haiku.png`. [Bằng chứng v8](../book-study-mvp/evidence.md), dòng 5–24, 35–38, 48–61, xác nhận dữ liệu Sonnet/Haiku thật đã lưu từ trước. Ảnh là bằng chứng lịch sử, không phải lượt gọi mới hoặc thử nghiệm người học đã được xác nhận. Dòng chọn chat “GPT-6 Luna” trong ảnh không đổi nguồn của quiz đã lưu thành Luna.
- Quiz không phải bằng chứng API thật cho nhớ lại tự do hoặc mổ xẻ ví dụ. Những tính năng đó có thể được giới thiệu theo README/mã nguồn và minh họa đúng loại dữ liệu.
- SRT và văn bản caption hiện khớp lời dẫn. Review này không xác nhận phát âm Kyoko, thời điểm cắt cảnh, độ rõ nhãn nguồn sau crop hoặc khả năng đọc phụ đề 1920×1080; agent chính cần kiểm tra bản cuối sau các chỉnh sửa được chấp nhận.

Status: DONE_WITH_CONCERNS
Summary: Hoàn tất review độc lập tiếng Nhật, giới hạn hành vi và nguồn ảnh; đã ghi 4 important cùng câu thay thế cụ thể, không có blocking trong phạm vi nội dung.
Concerns: Cần giới hạn đúng lời giải thích routing/kết quả, nêu điều kiện PDF có chữ, nhận diện các ảnh fixture khi sử dụng và đồng bộ bản dựng sau chỉnh sửa. Không chạy app hoặc API trả phí; không sửa triển khai.
