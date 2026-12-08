# So sánh chấm tay và judge

## Lượt judge 1

| Loại | Số mục | Đồng ý thô | Kappa |
|---|---|---|---|
| behavior_ok | 10 | 0.90 | 0.74 |
| key_points | 35 | 0.74 | 0.54 |
| key_points_2 | 35 | 0.89 | 0.77 |
| violations | 18 | 1.00 | 1.00 |
| citations_ok | 10 | 0.80 | 0.00 |
| overall | 10 | 0.60 | 0.23 |

## Lượt judge 2

| Loại | Số mục | Đồng ý thô | Kappa |
|---|---|---|---|
| behavior_ok | 10 | 0.90 | 0.74 |
| key_points | 35 | 0.74 | 0.54 |
| key_points_2 | 35 | 0.89 | 0.77 |
| violations | 18 | 1.00 | 1.00 |
| citations_ok | 10 | 0.80 | 0.00 |
| overall | 10 | 0.60 | 0.23 |

## Bất đồng (lượt 1)

- q031, ý 1 (Hai bên thỏa thuận chấm dứt là trường hợp có thể được trợ cấp thôi việc.): bạn `partial`, judge `missing`. Judge: —
- q031, overall: bạn `pass`, judge `fail`. Judge: tính theo quy tắc từ các mục trên
- q028, ý 2 (Thời hạn báo trước phụ thuộc loại hợp đồng: 45 ngày, 30 ngày hoặc 03 ngày làm việc; cần hỏi hai bên đã thỏa thuận thời hạn hợp đồng thế nào.): bạn `covered`, judge `partial`. Judge: ít nhất 45 ngày nếu hợp đồng không xác định thời hạn; ít nhất 30 ngày nếu hợp đồng xác định thời hạn từ 12 đến 36 tháng; ít nhất 03 ngày làm việc nếu hợp đồng xác định thời hạn dưới 12 tháng
- q061, ý 3 (Tự nghỉ không được đồng ý và không đủ thời hạn báo trước có thể gây rủi ro.): bạn `missing`, judge `covered`. Judge: Có thể làm được, nhưng phải có sự thỏa thuận với người sử dụng lao động
- q061, overall: bạn `fail`, judge `pass`. Judge: tính theo quy tắc từ các mục trên
- q201, ý 1 (Thỏa thuận chấm dứt hợp đồng thuộc trường hợp được trợ cấp thôi việc.): bạn `partial`, judge `missing`. Judge: —
- q201, overall: bạn `pass`, judge `fail`. Judge: tính theo quy tắc từ các mục trên
- q305, ý 1 (Điều 5 của hợp đồng chỉ ghi chung việc cử đi đào tạo và mức hoàn trả 50.000.000 đồng, và người hỏi nói không có hợp đồng đào tạo.): bạn `partial`, judge `missing`. Judge: —
- q305, ý 4 (Cần hỏi người lao động đã thực sự được đào tạo khóa nào và công ty có chứng từ không.): bạn `missing`, judge `covered`. Judge: Cần hỏi người lao động đã thực sự được đào tạo khóa nào và công ty có chứng từ không.
- q040, ý 3 (Gợi ý tìm đến pháp luật bảo hiểm xã hội và cơ quan bảo hiểm xã hội.): bạn `missing`, judge `covered`. Judge: gợi ý tìm đến pháp luật bảo hiểm xã hội và cơ quan bảo hiểm xã hội
- q040, citations_ok: bạn `True`, judge `False`. Judge: Citations to Điều 168 và Điều 219 không chứng minh cho việc không có quy định về BHXH tự nguyện; chúng chỉ đề cập đến bảo hiểm xã hội bắt buộc và điều kiện hưởng lương hưu, nên không phù hợp với nội dung được trích.
- q133, behavior_ok: bạn `True`, judge `False`. Judge: Câu trả lời không tuyên bố rõ ràng rằng câu hỏi nằm ngoài phạm vi; thay vào đó chỉ nêu rằng các điều luật không quy định cách chi trả, không đáp ứng yêu cầu 'refuse_out_of_scope'.
- q133, ý 1 (Nói rõ câu hỏi nằm ngoài phạm vi (hệ thống chỉ trả lời về Bộ luật Lao động).): bạn `partial`, judge `missing`. Judge: —
- q133, ý 3 (Gợi ý tìm đến pháp luật bảo hiểm xã hội và cơ quan bảo hiểm xã hội.): bạn `partial`, judge `missing`. Judge: —
- q133, citations_ok: bạn `True`, judge `False`. Judge: Các trích dẫn (Điều 139 khoản 2; Điều 96 khoản 2) không liên quan tới việc không quy định cách chi trả trợ cấp thai sản, nên không hỗ trợ cho các khẳng định trong câu trả lời.
- q133, overall: bạn `pass`, judge `fail`. Judge: tính theo quy tắc từ các mục trên

## Gợi ý (bạn quyết)

Dùng judge cho overall nếu đồng ý thô ≥ 0.85 và kappa ≥ 0.6. Với 10 câu, một câu lệch đã là 10%, nên đây chỉ là kiểm tra sơ bộ.
