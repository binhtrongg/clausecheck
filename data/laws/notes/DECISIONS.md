# Quyết định khi tách Bộ luật Lao động

Ghi lại các quyết định để sau không phải xét lại. Nguồn và SHA-256: xem `raw/SOURCE.md`.

## 1. Trạng thái văn bản hợp nhất (tại 12/02/2026)

- Văn bản chứa **nội dung đã sửa đổi**, không chỉ ghi chú. Ví dụ Điều 139 khoản 1 là nội dung của Luật Dân số 113/2025 (có hiệu lực 01/07/2026), và chú thích 44 ghi rõ điều đó.
- Có 12 mốc hiệu lực trong chú thích: 01/01/2021 (luật gốc), 01/01/2026 và 01/07/2026. Mốc muộn nhất trong chú thích là 01/07/2026.
- **Kết luận này chỉ đúng với các chú thích trong văn bản, không đúng với toàn bộ luật.** Luật số 52/2026/QH16 (thông qua 21/11/2026, hiệu lực 01/03/2027) sửa Bộ luật Lao động nhưng không nằm trong văn bản hợp nhất. Xem mục 8.
- Văn bản **không chứa nguyên văn trước các sửa đổi**. Hệ quả: nhóm câu hỏi theo thời gian chỉ trả lời được ở nghĩa "hiện hành". Muốn trả lời cho thời điểm trước 01/07/2026 hoặc 01/01/2026 cần nguồn khác và phải đánh dấu rõ.

## 2. Cấu trúc amendments

- Mỗi chú thích sửa đổi là một bản ghi: `footnote_no`, `raw_text` (nguyên văn chú thích, để không mất thông tin khi tách sai), `amending_law` (có thể `null`), `effective_dates` (danh sách, có thể rỗng; không ép một ngày).
- Gắn ở mức **khoản** (`Clause.amendments`) khi chú thích đánh dấu trên số khoản, ví dụ Điều 139 khoản 1, Điều 154 khoản 8a.
- Gắn ở mức **điều** (`Article.amendments`) khi chú thích nằm ở tiêu đề điều.
- Chú thích 66 có 4 ngày vì văn bản trích dẫn nhiều mốc của luật khác, nên danh sách là đúng.

## 3. Chú thích cấp chương

- Chú thích 66 nằm ở tiêu đề chương "ĐIỀU KHOẢN THI HÀNH", ngay trước Điều 218. Parser gán nó cho điều đứng sau tiêu đề (Điều 218) với `scope: "chapter"`. Scope này cho biết chú thích áp dụng cho cả chương, không chỉ riêng Điều 218. Gán theo điều kế tiếp chỉ là cách lưu trữ, không phải quan hệ pháp lý.
- `scope` nhận ba giá trị: `clause` (dấu trên số khoản), `article` (dấu trên tiêu đề điều), `chapter` (dấu trên tiêu đề chương hoặc mục).
- Chú thích 1 nằm ở phần mở đầu, trước Điều 1, nên không gắn vào điều nào. Vẫn có bản ghi trong `footnotes.jsonl`.

## 4. Cách tách chú thích trong PDF

Dựa trên cỡ chữ (đo bằng pdfplumber, đã kiểm tra trên trang thật):
- 14 pt: nội dung luật.
- 9 pt: dấu chú thích trong thân điều (ví dụ "1.44": khoản 1, chú thích 44).
- 8 pt: số chú thích ở cuối trang.
- 12 pt: nội dung chú thích ở cuối trang.

Vùng chú thích chỉ gồm dòng nhỏ nằm **dưới** dòng thân cuối cùng của trang. Số chú thích có 2 chữ số có thể bị tách thành hai ký tự (ví dụ "2" "2" = 22), nên các chữ số cỡ nhỏ đứng sát nhau được gộp lại.

Kiểm tra: tập số chú thích trong thân điều bằng đúng tập số chú thích đọc được từ cuối trang (trừ chú thích 1 ở phần mở đầu).

## 5. Các dòng nghi ngờ (trước đây ghi trong review_suspect_lines.txt)

Đã đối chiếu: đó là dòng xuống dòng của viện dẫn, ví dụ "...Điều" ở cuối dòng và "62 của Bộ luật này." ở dòng sau. Đây là nội dung điều luật, giữ trong văn bản. File không còn được tạo.

## 6. Kiểm tra chất lượng đã chạy

- 220 điều, 17 chương, số điều liên tục 1..220.
- Số khoản và số điểm theo thứ tự (điểm dùng bảng chữ cái tiếng Việt: a b c d đ e g h i k l m n o p q r s t u v x y).
- 1.003 đoạn khoản và điểm đều **khớp nguyên văn** với văn bản gốc. Không có chữ nào bị mất hoặc thêm.
- Viện dẫn: loại các viện dẫn sang luật khác (ví dụ "Điều 328 của Bộ luật Tố tụng hình sự"). Ví dụ Điều 36 có viện dẫn 16, 31, 169, đã đối chiếu.

## 6a. Quy tắc bổ sung sau review PR #2

- Tiêu đề điều dài xuống dòng: dòng tiếp theo được nối vào tiêu đề khi tiêu đề chưa có khoản nào và dòng đó bắt đầu bằng chữ thường hoặc bằng số kèm chữ ("15 tuổi…", Điều 147). Khoản luôn có dấu chấm sau số ("1. Cấm…") nên không bị nhầm. Điều 36, 147 và 219 có test trên PDF thật.
- Đoạn trích dẫn của luật khác (mở bằng “ và đóng bằng ”) được **giữ làm nội dung** của điều chứa nó (ví dụ phần trích của Điều 219 nằm trong điểm a khoản 1). Không đọc đánh số trong đoạn trích thành khoản của điều này. Test kiểm toàn bộ dòng thân của Điều 219 khớp từng ký tự với nội dung đã parse.
- Viện dẫn tới luật khác bị loại: nội dung trong “…”, tail "của Bộ luật/Luật …", và viện dẫn đứng ngay sau lệnh sửa đổi ("Sửa đổi, bổ sung Điều X", "Bãi bỏ khoản Y Điều X") ở đầu câu. Viện dẫn trong câu thường có "sửa đổi" (ví dụ "Việc sửa đổi nội quy theo Điều 118") vẫn được giữ.
- Viện dẫn liệt kê ("các điều 35, 36 và 37") được lấy đủ.
- Chú thích cấp chương (scope "chapter") áp dụng cho mọi điều cùng chương.
- 29 trên 220 điều dài hơn 1500 ký tự khi tính tiêu đề. Điều 219 (khoản 1 và 2) và 36, 174 có chunk khoản trên 1500 ký tự. Cần kiểm tra giới hạn đầu vào của embedder trước khi chọn, không tự cắt nhỏ ở bước này.

## 7. Chưa làm

- Bản quyền văn bản trước khi công khai repo: còn [kiểm tra].
- Soi tay thêm điều để làm golden set: đã soi 7 điều (3, 36, 59, 61, 139, 154, 218).

## 8. Luật đã thông qua nhưng chưa có hiệu lực

- Luật số 52/2026/QH16, thông qua 21/11/2026, hiệu lực 01/03/2027. Sửa Bộ luật Lao động và bốn luật khác. Ghi trong `data/laws/notes/pending_amendments.json`, **không** gộp vào `amendments` của văn bản hợp nhất.
- Các điều liên quan: 112 (nghỉ lễ, tết), 73 (thương lượng tập thể), 151 (lao động nước ngoài), 202 (đình công), và Mục 5 (cho thuê lại, Điều 52–58). Chỉ đã đối chiếu tiêu đề điều trong văn bản hợp nhất; nội dung sửa đổi chưa xác minh.
- Trạng thái: **chưa xác minh bản văn chính thức**. Số hiệu và ngày thông qua khớp giữa các nguồn thứ cấp (thuvienphapluat.vn, luatvietnam.vn, VASEP). Phải đối chiếu Điều 1 của luật này trước khi trả lời như đã xác nhận.
- Cách dùng khi trả lời: nội dung hiện hành lấy từ văn bản hợp nhất, kèm cảnh báo "sắp thay đổi" nếu điều đó nằm trong `pending`. Ví dụ: "Theo văn bản hợp nhất ngày 12/02/2026. Có luật mới được thông qua ngày 21/11/2026, hiệu lực 01/03/2027, sẽ thay đổi nội dung này."
- Golden set: nhóm câu hỏi "hiệu lực theo thời gian" đổi thành hai loại, "hiện hành" và "sắp thay đổi". Không có nhóm câu hỏi về nội dung trước sửa đổi, vì văn bản không chứa nội dung đó.
