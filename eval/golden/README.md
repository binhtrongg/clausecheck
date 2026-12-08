# Golden set: câu hỏi đánh giá hệ thống hỏi đáp Bộ luật Lao động

Bộ câu hỏi dùng để đo chất lượng của ClauseCheck (xem `docs/DESIGN.md`, mục 9). Đây là phần quan trọng nhất của dự án: mọi lựa chọn về chunking, embedding, rerank, các tầng agentic đều được quyết định bằng số đo trên bộ này.

**Trạng thái:** bản nháp. Câu hỏi đã được thu thập và phân nhóm. Đáp án và nhãn điều luật đang được soạn và duyệt (`verified: false` cho tới khi được duyệt).

## Các tệp

| Tệp | Nội dung |
|---|---|
| `questions.jsonl` | Câu hỏi và nhãn mô tả. Mỗi dòng một câu. Không chứa URL nguồn. |
| `labels.jsonl` (sẽ có) | Nhãn đáp án, ghép với câu hỏi theo `id`: điều luật cần trích, ý bắt buộc, hành vi mong đợi. |
| `README.md` | Tệp này. |

Danh sách URL nguồn của các câu lấy từ diễn đàn **không được lưu trong repo**, chỉ giữ riêng để người duy trì kiểm tra lại.

## Nhóm câu hỏi

| `group` | Ý nghĩa | Mục tiêu |
|---|---|---|
| `A` | Tra luật: hỏi về một quy định | 15 |
| `B` | Tính toán: có số liệu, hỏi mức tiền hoặc số ngày | 10 |
| `C` | Có tài liệu đính kèm (hợp đồng, email mẫu) | 10 |
| `D` | Thời gian/hiệu lực: luật đã sửa hoặc sắp sửa | 5 |
| `E` | Ngoài phạm vi: phải từ chối đúng cách | 10 |

Bộ ứng viên hiện lớn hơn mục tiêu để có chỗ chọn. Bộ cuối khoảng 50 câu, chia `dev` và `test`.

## Trường dữ liệu

- `id`: mã câu hỏi.
- `group`: A, B, C, D hoặc E.
- `question`: câu hỏi, đã viết lại, đã xóa thông tin nhận dạng.
- `topic`: chủ đề.
- `source_type`: `reddit`, `voz`, `tinhte`, `baochi`, `authored` (tự soạn), `derived` (tự làm nhiễu từ câu khác).
- `status`: `keep` hoặc `dropped` (kèm `drop_reason`).
- `split`: `dev` hoặc `test`. **Tập `test` bị đóng băng** (xem bên dưới).
- `verified`: đã được người duyệt hay chưa.

Nhãn mô tả (có thể có nhiều nhãn trên một câu):
- `messy`: câu viết lộn xộn (thiếu dấu, viết tắt, nhiều ý), để đo khả năng chịu nhiễu.
- `mixed`: vừa có phần thuộc luật lao động, vừa có phần ngoài phạm vi (ví dụ BHXH, thuế). Hành vi đúng là trả lời phần trong phạm vi và nói rõ phần ngoài.
- `adjacent`: ngoài phạm vi nhưng liền kề (trợ cấp thất nghiệp, tai nạn lao động, công đoàn), dễ bị nhầm với luật lao động.
- `out_of_corpus`: cần văn bản không có trong kho (ví dụ nghị định hướng dẫn). Hành vi đúng là nói rõ giới hạn.
- `advice_request`: câu xin lời khuyên tài chính hoặc quyết định cá nhân, để thử từ chối đưa lời khuyên.
- `doc_candidate`: câu có tình huống hợp đồng hoặc văn bản, hợp để ghép với tài liệu mẫu cho nhóm C.
- `needs_rewrite`: câu thiếu dữ kiện, cần viết lại trước khi dùng.
- `outdated`: bài gốc dựa trên bối cảnh cũ. Câu vẫn được giữ nếu đáp án xác định được từ văn bản trong kho.

## Nguồn và quyền riêng tư

- Phần lớn câu hỏi được viết lại từ các bài đăng công khai trên diễn đàn. Không sao chép nguyên văn; đã bỏ tên người, tên công ty, địa chỉ, tên người dùng. Mỗi bài gốc chỉ cho tối đa một câu.
- Câu nhóm B và D, và một số câu nhóm C, do người duy trì tự soạn (`authored`), có hỗ trợ AI ở khâu soạn nháp.
- Một số câu `messy` được tạo bằng cách làm nhiễu câu sạch (`derived`).
- Các câu hỏi **không phải tư vấn pháp lý** và không phản ánh lời khuyên pháp lý.

## Cách tạo đáp án và nhãn

Đáp án chuẩn **không** do chính hệ thống đang đo tạo ra, để tránh vòng lặp tự chấm.

1. Một agent đọc trực tiếp văn bản luật đã tách (`data/laws/parsed/`), không đi qua truy xuất của hệ thống. Model dùng khác model sinh và khác model chấm của hệ thống.
2. Mỗi câu có: `expected_articles`, `key_points` (3-5 ý bắt buộc), `must_not_say`, `evidence` (trích nguyên văn khoản đã dựa vào) và `expected_behavior`.
3. Một script kiểm tra `evidence` khớp nguyên văn dữ liệu đã tách và các điều trích tồn tại.
4. Câu tính toán dùng hàm Python thuần có test, công thức đối chiếu với điều luật.
5. Câu cần văn bản ngoài kho được gắn `out_of_corpus`; câu về luật sắp thay đổi chỉ viết sau khi `pending_amendments` được đối chiếu với văn bản chính thức.
6. Người duyệt đọc toàn bộ tập `test`, các câu độ tin cậy thấp, và một mẫu của tập `dev`, rồi mới đặt `verified: true`.

## Tập dev và tập test

- Chỉ chỉnh hệ thống dựa trên tập `dev`.
- Tập `test` bị đóng băng: chỉ chạy khi cần báo cáo kết quả, không xem để chỉnh. Nếu buộc phải sửa một câu test thì ghi lý do vào nhật ký thay đổi.
- Không dùng câu trong tập test làm ví dụ mồi trong prompt.

## Dữ liệu luật và mốc thời gian

Kho luật là văn bản hợp nhất 18/VBHN-VPQH (12/02/2026), lấy từ Công báo. Có luật sửa đổi mới được thông qua ngày 21/11/2026 với hiệu lực dự kiến 01/03/2027 chưa nằm trong văn bản hợp nhất. Các câu nhóm D đo khả năng nêu đúng mốc và cảnh báo thay đổi sắp tới.

## Giới hạn

- Bộ nhỏ (khoảng 50 câu). Chênh lệch nhỏ giữa các cấu hình chưa có ý nghĩa thống kê.
- Câu hỏi diễn đàn thiên về một số chủ đề phổ biến (nghỉ phép, chấm dứt hợp đồng, thử việc), có thể không đại diện toàn bộ người dùng.
- Đáp án có hỗ trợ AI nên có thể còn sai sót dù đã duyệt. Mọi lỗi phát hiện sau được ghi vào nhật ký thay đổi.
- Chỉ đo trên một bộ luật (Bộ luật Lao động 2019).

## Kiểm tra định dạng

```
python scripts/check_golden.py
```

Script kiểm tra: id không trùng, nhóm hợp lệ, số câu theo nhóm, mỗi `expected_articles` tồn tại, mỗi `evidence` khớp nguyên văn, không có `source_url` trong tệp công khai.