# So sánh chấm tay và judge

## Lượt judge 1

| Loại | Số mục | Đồng ý | Đồng ý thô | Kappa |
|---|---|---|---|---|
| behavior_ok | 10 | 10 | 1.00 | 1.00 |
| key_points | 36 | 31 | 0.86 | 0.74 |
| key_points_2 | 36 | 33 | 0.92 | 0.83 |
| violations | 22 | 22 | 1.00 | không xác định |
| citations_ok | 10 | 9 | 0.90 | không tính (một phía chỉ có một giá trị) |
| overall (số phụ) | 10 | 10 | 1.00 | 1.00 |

Điểm mềm trên ý required (covered 1, partial 0,5, missing 0):

| Câu | Chấm tay | Judge |
|---|---|---|
| q060 | 0.33 | 0.33 |
| q027 | 0.38 | 0.50 |
| q034 | 0.50 | 0.50 |
| q203 | 1.00 | 1.00 |
| q202 | 0.75 | 0.75 |
| q205 | 1.00 | 1.00 |
| q306 | 0.33 | 0.33 |
| q215 | 0.50 | 0.50 |
| q018 | 1.00 | 1.00 |
| q121 | 0.67 | 0.67 |
| **trung bình** | 0.65 | 0.66 |

Chênh lệch tuyệt đối trung bình mỗi câu: 0.01.

Verdict bị hạ vì dẫn chứng không hợp lệ: 1.

## Lượt judge 2

| Loại | Số mục | Đồng ý | Đồng ý thô | Kappa |
|---|---|---|---|---|
| behavior_ok | 10 | 10 | 1.00 | 1.00 |
| key_points | 36 | 31 | 0.86 | 0.74 |
| key_points_2 | 36 | 33 | 0.92 | 0.83 |
| violations | 22 | 22 | 1.00 | không xác định |
| citations_ok | 10 | 9 | 0.90 | không tính (một phía chỉ có một giá trị) |
| overall (số phụ) | 10 | 10 | 1.00 | 1.00 |

Điểm mềm trên ý required (covered 1, partial 0,5, missing 0):

| Câu | Chấm tay | Judge |
|---|---|---|
| q060 | 0.33 | 0.33 |
| q027 | 0.38 | 0.50 |
| q034 | 0.50 | 0.50 |
| q203 | 1.00 | 1.00 |
| q202 | 0.75 | 0.75 |
| q205 | 1.00 | 1.00 |
| q306 | 0.33 | 0.33 |
| q215 | 0.50 | 0.50 |
| q018 | 1.00 | 1.00 |
| q121 | 0.67 | 0.67 |
| **trung bình** | 0.65 | 0.66 |

Chênh lệch tuyệt đối trung bình mỗi câu: 0.01.

Verdict bị hạ vì dẫn chứng không hợp lệ: 1.

## Bất đồng (lượt 1)

- q027, ý 4 (Biên bản đơn thuần chưa đủ; công ty phải chứng minh được.): bạn `partial`, judge `covered`. Judge: Việc “liên tục lập biên bản” tự nó không đủ để kết luận là tái phạm theo [Điều 125, khoản 3].
- q027, citations_ok: bạn `False`, judge `True`. Judge: Các trích dẫn được sử dụng đúng với nội dung của Điều 125 và Điều 118; không gán nội dung không có trong các điều luật được trích.
- q034, ý 2 (Chỉ bất khả kháng mới được chậm, không quá 30 ngày; chậm từ 15 ngày trở lên phải đền bù ít nhất bằng tiền lãi.): bạn `partial`, judge `covered`. Judge: Nếu chậm do bất khả kháng, công ty đã tìm mọi biện pháp khắc phục thì không được chậm quá 30 ngày; nếu chậm từ 15 ngày trở lên thì phải đền bù theo quy định [Điều 97, khoản 4].
- q034, ý 3 (Người lao động có thể yêu cầu trả đủ; tranh chấp qua hòa giải viên lao động trước khi ra trọng tài hoặc tòa án.): bạn `partial`, judge `missing`. Judge: —
- q306, ý 1 (Theo email ngày 10/12/2026: hợp đồng không xác định thời hạn, xin làm đến hết 25/12/2026, tức báo trước khoảng 15 ngày.): bạn `partial`, judge `missing`. Judge: —
- q306, ý 5 (Nói rõ chỗ chưa chắc: các điều trên không nói trực tiếp công ty có được giữ hoặc bù trừ lương tháng 12 vào tiền bồi thường hay không.): bạn `covered`, judge `missing`. Judge: —

## Gợi ý (bạn quyết)

Số chính: behavior_ok, must_not_say và điểm mềm. Có thể dùng judge nếu behavior_ok đồng ý ≥ 0.85 (kappa ≥ 0.6) và chênh lệch điểm mềm trung bình ≤ 0.10. Với 10 câu, một câu lệch đã là 10%, nên đây chỉ là kiểm tra sơ bộ.
