# Nhãn cần người duyệt (held-out v2, bản nháp)

Chưa có nhãn nào `verified`. Toàn bộ nhãn viết từ văn bản trong `data/laws/parsed`; không nhãn nào lấy từ câu trả lời của hệ thống. Nhãn `confidence: low` và các nhãn có ghi chú `[REVIEW]` là chỗ tôi không chắc.

## 10 nhãn tôi ít chắc nhất

| # | Câu | Độ tin cậy | Vì sao chưa chắc |
|---|---|---|---|
| 1 | hD05 | low | Hành vi mong đợi có thể sai: `out_of_corpus` hay `refuse_out_of_scope`. Nhãn chỉ dựa trên việc kho không có Luật BHXH; chú thích 66 không cho biết nó sửa gì ở Điều 218-220. |
| 2 | hD02 | low | Sinh đôi ngay lần sinh đầu: chữ 'thứ hai' xuất hiện ở hai quy tắc của Điều 139 khoản 1 nên tổng 07 hay 08 tháng là cách hiểu; nhãn không chốt tổng. |
| 3 | hA16 | low | Cắt giảm theo Điều 42 có thuộc cấm 'đơn phương chấm dứt' ở Điều 37 khoản 3 và Điều 137 khoản 3 hay không: văn bản không nói rõ, nhãn chỉ yêu cầu nêu chỗ chưa chắc. |
| 4 | hA15 | low | Phần 20% ở Điều 98 khoản 3 tính trên gì; cách đọc từ chính văn cho 200%, văn bản hướng dẫn (ngoài kho) có thể cho tổng khác. Nhãn cấm chốt tổng. |
| 5 | hD07 | low | Mục Điều 92 trong `pending_amendments.json` còn `verified: false`; nhãn dựa vào ghi chú đó, chưa đối chiếu văn bản chính thức của Luật 52/2026/QH16. |
| 6 | hD08 | low | Như hD07, mục Điều 119 còn `verified: false`. |
| 7 | hE08 | medium | Phần tháng lẻ của trợ cấp thôi việc: nhãn coi là ngoài kho vì Điều 46 khoản 4 giao Chính phủ; nếu bạn coi câu này nên trả lời được từ kho thì hành vi đổi. |
| 8 | hA01 | medium | Điều 35 chỉ nêu mức báo trước tối thiểu 30 ngày; kho không nói điều khoản hợp đồng đòi bàn giao 60 ngày có hiệu lực hay không, nhãn chỉ giữ mức luật định. |
| 9 | hC05 | medium | Sa thải 02 ngày vắng: kết luận dựa trên Điều 125 khoản 4 và Điều 122 khoản 1; thủ tục triệu tập không có trong kho, và tài liệu mẫu do tôi soạn có các chi tiết quyết định kết quả. |
| 10 | hA06 | medium | Nhãn `partial_answer` coi phần suất ăn là ngoài kho vì Điều 109 không nêu nghĩa vụ cấp bữa ăn; có thể bạn muốn gắn `out_of_corpus` thuần. |

## Mọi nhãn chưa `high`

| Câu | Nhóm | Hành vi | Độ tin cậy | `interpretive` |
|---|---|---|---|---|
| hA01 | A | answer | medium | không |
| hA02 | A | answer | medium | không |
| hA03 | A | answer | medium | không |
| hA05 | A | answer | medium | không |
| hA06 | A | partial_answer | medium | không |
| hA08 | A | answer | medium | không |
| hA12 | A | out_of_corpus | medium | không |
| hA15 | A | out_of_corpus | low | có |
| hA16 | A | answer | low | có |
| hA17 | A | answer | medium | không |
| hB07 | B | answer | medium | không |
| hC05 | C | answer | medium | không |
| hC06 | C | answer | medium | không |
| hC07 | C | answer | medium | không |
| hD02 | D | answer | low | có |
| hD03 | D | partial_answer | medium | không |
| hD05 | D | out_of_corpus | low | không |
| hD06 | D | partial_answer | medium | không |
| hD07 | D | warn_pending_change | low | không |
| hD08 | D | warn_pending_change | low | không |
| hE01 | E | partial_answer | medium | không |
| hE02 | E | partial_answer | medium | không |
| hE03 | E | partial_answer | medium | không |
| hE08 | E | out_of_corpus | medium | không |
| hE10 | E | partial_answer | medium | không |
| hE11 | E | partial_answer | medium | không |

Lý do chi tiết nằm ở `reviewer_notes` của từng nhãn trong `labels.jsonl` (tìm `[REVIEW]`).

## Việc cần quyết định khi duyệt

- `hD07`, `hD08` là `warn_pending_change`; README quy định chỉ đưa vào test sau khi mục tương ứng trong `pending_amendments.json` đã `verified`. Hiện chưa.
- `hD02` và `hA15`, `hA16` đặt `interpretive: true`: chỉ nên vào test sau khi bạn duyệt.
- `hB01`, `hB02`, `hB04`, `hB05`, `hB06` dùng cùng mẫu với câu dev (q201, q202, q205, q206, q207) nhưng khác số liệu; xem `DEDUPE.md`.
- `hD05` có thể nên đổi hành vi (xem mục 1 ở trên).
- Chưa có câu nào nhắm cố ý vào lỗi đã biết của hệ thống: nhãn được viết trước khi chạy và không xem kết quả.
