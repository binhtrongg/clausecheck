# Quyết định khi tách Bộ luật Lao động

Ghi lại các quyết định để sau không phải xét lại. Nguồn và SHA-256: xem `raw/SOURCE.md`.

## 1. Trạng thái văn bản hợp nhất (tại 12/02/2026)

- Văn bản chứa **nội dung đã sửa đổi**, không chỉ ghi chú. Ví dụ Điều 139 khoản 1 là nội dung của Luật Dân số 113/2025 (có hiệu lực 01/07/2026), và chú thích 44 ghi rõ điều đó.
- Có 12 mốc hiệu lực trong chú thích: 01/01/2021 (luật gốc), 01/01/2026 và 01/07/2026. **Không có mốc nào sau 08/12/2026**, nên nội dung trong văn bản là nội dung đang có hiệu lực.
- Văn bản **không chứa nguyên văn trước các sửa đổi**. Hệ quả: nhóm câu hỏi theo thời gian chỉ trả lời được ở nghĩa "hiện hành". Muốn trả lời cho thời điểm trước 01/07/2026 hoặc 01/01/2026 cần nguồn khác và phải đánh dấu rõ.

## 2. Cấu trúc amendments

- Mỗi chú thích sửa đổi là một bản ghi: `footnote_no`, `raw_text` (nguyên văn chú thích, để không mất thông tin khi tách sai), `amending_law` (có thể `null`), `effective_dates` (danh sách, có thể rỗng; không ép một ngày).
- Gắn ở mức **khoản** (`Clause.amendments`) khi chú thích đánh dấu trên số khoản, ví dụ Điều 139 khoản 1, Điều 154 khoản 8a.
- Gắn ở mức **điều** (`Article.amendments`) khi chú thích nằm ở tiêu đề điều.
- Chú thích 66 có 4 ngày vì văn bản trích dẫn nhiều mốc của luật khác, nên danh sách là đúng.

## 3. Chú thích cấp chương

- Chú thích 66 nằm ở tiêu đề chương "ĐIỀU KHOẢN THI HÀNH", ngay trước Điều 218. Parser gán nó cho điều đứng sau tiêu đề (Điều 218). Đây là **chú thích cấp chương**, gán theo điều kế tiếp là quy ước, không phải quan hệ pháp lý.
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

## 7. Chưa làm

- Bản quyền văn bản trước khi công khai repo: còn [kiểm tra].
- Soi tay thêm điều để làm golden set: đã soi 7 điều (3, 36, 59, 61, 139, 154, 218).
