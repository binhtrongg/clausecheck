# plan_once trên tập dev 44 câu: kết quả đo lại C1, C2 (17/12/2026)

Nhánh C được đo lại trên `c64bebd` (lỗi vòng calc đã sửa), runner `09a13b4` (`--c-only`). A và R là số của đêm trước (`e58f65e`, chưa sửa), không đo lại; có thể lệch theo giờ giữa hai đêm. Cổng tìm kiếm không đo lại (độ phủ tìm kiếm 0,961 so với 0,952, qua).

Báo cáo thô: `dev-planner-arch-{C1,C2}-20261217...` không đưa vào git, `dev-planner-arch-{A,R}-20261216...` (đêm trước). Judge: `run-judge/dev-planner-arch-C1-20261216T195121Z.*` (Cerebras `gpt-oss-120b`), A đã chấm đêm trước.

## Bảng

| nhánh | TTFT p50 (s) | TTFT p95 (s) | lời gọi planner tối đa | chi phí/1000 (USD) | độ phủ điều bắt buộc | behavior_ok | điểm mềm |
|---|---|---|---|---|---|---|---|
| A (đêm trước) | 9,53 | 21,13 | 5 | 3,686 | 0,978 | 42/44 | 0,926 |
| C1 (mới) | 7,80 | 14,75 | 2 | 2,931 | 0,939 | 41/44 | 0,880 |
| C2 (mới) | 7,27 | 14,11 | 2 | 2,758 | 0,930 | không chấm (judge chỉ chạy C1) | không chấm |
| R (đêm trước) | 8,34 | 14,57 | 3 | 2,833 | 0,908 | chưa chấm | — |

Trung vị hiệu theo cặp (A trừ trung bình C1, C2, theo từng câu): **1,35 s**. C1 riêng 1,60 s; C2 riêng 1,73 s (so với A).

## Tiêu chí mục 6 (không đổi ngưỡng)

| tiêu chí | kết quả |
|---|---|
| 1. p50 của C1 và C2 thấp hơn A ≥ 2,0 s | C1 1,73 s (**trượt, sát ngưỡng: cách 0,27 s**); C2 2,26 s (đạt) |
| 1b. trung vị hiệu theo cặp ≥ 2,0 s | **trượt rõ**: 1,35 s |
| 2. p95 của C không cao hơn A quá 0,6 s | đạt |
| 3. behavior_ok không thấp hơn A; điểm mềm ≥ A − 0,03; không vi phạm mới | **trượt**: behavior_ok 41 so với 42 (q402: judge báo nêu sai rằng có thể kiện thẳng không cần hòa giải, vi phạm must_not_say); điểm mềm 0,880 < 0,896 (cách 0,016) |
| 4. chi phí/1000 ≤ 1,1 × A | đạt (0,75 lần A) |
| 5. không câu nào quá 2 lời gọi planner | đạt (tối đa 2, sau khi sửa lỗi) |

Vi phạm mới (so với A): không có. Các câu lỗi chung với A là q028, q133, q306, q307 (đã có ở A), chỉ q402 là lỗi mới về hành vi.

## Kết luận

Cờ `plan_once` **không đạt** mục 6 và giữ mặc định tắt. Lý do chắc chắn nhất là tiêu chí 1b (trung vị hiệu theo cặp 1,35 s, cần 2,0 s). Tiêu chí 1 ở C1 sát ngưỡng (1,73 s, cần 2,0 s) nhưng không đổi kết luận, vì 1b đã trượt rõ.

Chưa kết luận riêng về p50 của C1 và chưa có số A đo cùng đêm. Nếu muốn chắc chắn hơn về tiêu chí 1, cần chạy thêm một lượt A cùng đêm (khoảng 0,16 USD, cổng phiên còn khoảng 0,25 USD). Tôi không chạy thêm. Kết luận không đổi ngay cả khi p50 đạt, vì tiêu chí 3 đã trượt ở q402.
