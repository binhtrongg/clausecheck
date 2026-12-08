# Kéo điều được dẫn chiếu từ dense top 5 (độ sâu 1), tập dev

## Recall full / core

| Cấu hình | Nhóm | 5 | 10 | 20 |
|---|---|---|---|---|
| dense | A | 0.398 / 0.519 | 0.435 / 0.556 | 0.639 / 0.704 |
| dense | B | 0.806 / 0.806 | 0.861 / 0.861 | 0.861 / 0.861 |
| dense | C | 0.389 / 0.389 | 0.500 / 0.500 | 0.500 / 0.500 |
| dense | D | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| dense | E | 0.750 / 0.750 | 0.750 / 0.750 | 1.000 / 1.000 |
| dense | all | 0.595 / 0.644 | 0.640 / 0.689 | 0.746 / 0.773 |
| refs, thêm ≤ 3 | A | 0.398 / 0.519 | 0.528 / 0.648 | 0.667 / 0.759 |
| refs, thêm ≤ 3 | B | 0.806 / 0.806 | 1.000 / 1.000 | 1.000 / 1.000 |
| refs, thêm ≤ 3 | C | 0.389 / 0.389 | 0.444 / 0.444 | 0.500 / 0.500 |
| refs, thêm ≤ 3 | D | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| refs, thêm ≤ 3 | E | 0.750 / 0.750 | 0.750 / 0.750 | 1.000 / 1.000 |
| refs, thêm ≤ 3 | all | 0.595 / 0.644 | 0.708 / 0.758 | 0.795 / 0.833 |
| refs, thêm ≤ 5 | A | 0.398 / 0.519 | 0.528 / 0.648 | 0.667 / 0.759 |
| refs, thêm ≤ 5 | B | 0.806 / 0.806 | 1.000 / 1.000 | 1.000 / 1.000 |
| refs, thêm ≤ 5 | C | 0.389 / 0.389 | 0.389 / 0.389 | 0.500 / 0.500 |
| refs, thêm ≤ 5 | D | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| refs, thêm ≤ 5 | E | 0.750 / 0.750 | 0.750 / 0.750 | 1.000 / 1.000 |
| refs, thêm ≤ 5 | all | 0.595 / 0.644 | 0.701 / 0.750 | 0.795 / 0.833 |
| refs, thêm ≤ tất cả | A | 0.398 / 0.519 | 0.528 / 0.648 | 0.667 / 0.759 |
| refs, thêm ≤ tất cả | B | 0.806 / 0.806 | 1.000 / 1.000 | 1.000 / 1.000 |
| refs, thêm ≤ tất cả | C | 0.389 / 0.389 | 0.389 / 0.389 | 0.500 / 0.500 |
| refs, thêm ≤ tất cả | D | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| refs, thêm ≤ tất cả | E | 0.750 / 0.750 | 0.750 / 0.750 | 1.000 / 1.000 |
| refs, thêm ≤ tất cả | all | 0.595 / 0.644 | 0.701 / 0.750 | 0.795 / 0.833 |

## Cả ngữ cảnh, so cùng số điều

| Thêm | Số điều TB (min–max) | recall refs | recall dense cùng số điều |
|---|---|---|---|
| ≤ 3 | 6.9 (5–8) | 0.670 | 0.633 |
| ≤ 5 | 7.4 (5–10) | 0.670 | 0.640 |
| ≤ tất cả | 7.6 (5–12) | 0.670 | 0.640 |

## Từng câu (thêm ≤ 5), so với dense top 5

| Câu | Số điều thêm | Lấy lại được | Vẫn hụt |
|---|---|---|---|
| q021 | 1 | — | 98 |
| q027 | 1 | — | 36, 122 |
| q028 | 5 | — | 13, 14, 40 |
| q031 | 4 | 34 | — |
| q034 | 3 | — | 188, 190 |
| q036 | 2 | — | 13, 61, 188, 190 |
| q056 | 5 | — | 33 |
| q060 | 4 | 99 | 115 |
| q061 | 1 | — | 35 |
| q121 | 5 | — | 13 |
| q201 | 3 | 34 | — |
| q202 | 2 | 34 | 42 |
| q306 | 5 | — | 39, 40, 48, 94, 102 |
| q307 | 2 | — | 35, 39, 40, 48, 94, 102 |

Tốt lên 4: q031, q060, q201, q202. Giữ nguyên 18. Tệ đi 0 (chỉ thêm điều, không bỏ điều nào).

So với dense lấy **cùng số điều**: hơn ở 3 câu (q031, q060, q201), kém ở 2 câu (q027, q306).

## Hụt ở mọi cấu hình (top 5 của cả năm, và cả khi kéo refs)

| Câu | Điều | Tên điều | Nhóm điều |
|---|---|---|---|
| q027 | 122 | Nguyên tắc, trình tự, thủ tục xử lý kỷ luật lao động | khác |
| q028 | 13 | Hợp đồng lao động | hợp đồng (giao kết) |
| q028 | 14 | Hình thức hợp đồng lao động | hợp đồng (giao kết) |
| q028 | 40 | Nghĩa vụ của người lao động khi đơn phương chấm dứt hợp đồng lao động trái pháp luật | chấm dứt |
| q034 | 188 | Trình tự, thủ tục hòa giải tranh chấp lao động cá nhân của hòa giải viên lao động | giải quyết tranh chấp |
| q034 | 190 | Thời hiệu yêu cầu giải quyết tranh chấp lao động cá nhân | giải quyết tranh chấp |
| q036 | 13 | Hợp đồng lao động | hợp đồng (giao kết) |
| q036 | 61 | Học nghề, tập nghề để làm việc cho người sử dụng lao động | khác |
| q036 | 188 | Trình tự, thủ tục hòa giải tranh chấp lao động cá nhân của hòa giải viên lao động | giải quyết tranh chấp |
| q036 | 190 | Thời hiệu yêu cầu giải quyết tranh chấp lao động cá nhân | giải quyết tranh chấp |
| q056 | 33 | Sửa đổi, bổ sung hợp đồng lao động | khác |
| q060 | 115 | Nghỉ việc riêng, nghỉ không hưởng lương | khác |
| q121 | 13 | Hợp đồng lao động | hợp đồng (giao kết) |
| q306 | 39 | Đơn phương chấm dứt hợp đồng lao động trái pháp luật | chấm dứt |
| q306 | 48 | Trách nhiệm khi chấm dứt hợp đồng lao động | chấm dứt |
| q306 | 94 | Nguyên tắc trả lương | lương |
| q306 | 102 | Khấu trừ tiền lương | lương |
| q307 | 39 | Đơn phương chấm dứt hợp đồng lao động trái pháp luật | chấm dứt |
| q307 | 40 | Nghĩa vụ của người lao động khi đơn phương chấm dứt hợp đồng lao động trái pháp luật | chấm dứt |
| q307 | 48 | Trách nhiệm khi chấm dứt hợp đồng lao động | chấm dứt |
| q307 | 94 | Nguyên tắc trả lương | lương |
| q307 | 102 | Khấu trừ tiền lương | lương |

| Nhóm điều | Số lượt hụt |
|---|---|
| chấm dứt | 6 |
| khác | 4 |
| hợp đồng (giao kết) | 4 |
| giải quyết tranh chấp | 4 |
| lương | 4 |
