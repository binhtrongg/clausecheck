# Đo trên profile shipping, tập test

Git: `244750e-dirty`, agent: shipping profile, planner=False, tool_step_reasoning=default: plan-v0.

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `none`, prompt `answer-v3`, streaming True. Judge `gpt-oss-120b`, chi phí chấm 0.0528 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). `refuse_unlawful` (q311, q312) chưa được người hiệu chỉnh; hai câu này chưa duyệt. Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Tổng

- Câu có câu trả lời: 24/24; được chấm: 24.
- Điểm mềm: 0.745; behavior_ok: 21/24; đạt tổng thể: 15/24.
- Recall@5 của xếp hạng dense: 0.576; recall của ngữ cảnh đưa vào câu trả lời: 0.844 (câu có nhãn điều luật).
- Chi phí sinh mỗi 1000 câu: 3.60 USD; câu chạm trần tool_limit: 12/24.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 6 | 6/6 | 0.778 | 0 | 6/6 | 0.883 | - |
| B | 4 | 4/4 | 0.906 | 0 | 3/4 | 1.000 | - |
| C | 7 | 7/7 | 0.750 | 0 | 7/7 | 0.704 | - |
| D | 3 | 0/3 | 0.222 | 2 | 3/3 | 1.000 | - |
| E | 4 | 4/4 | 0.917 | 0 | 4/4 | 0.500 | - |

## Công cụ

- Nhóm B: 3 lần gọi công cụ tính, 3/4 câu có gọi (q204=1, q206=1, q208=1, q209=0).
- Nhóm D dùng pending_amendments: 0/3 câu (q211=[], q212=[], q216=[]).
- Chạm trần tool_limit: 12/24 câu ['q001', 'q026', 'q039', 'q054', 'q209', 'q211', 'q301', 'q303', 'q304', 'q308', 'q309', 'q310'].

## Chi phí và độ trễ

- Chi phí thật (sinh câu trả lời): 0.0864 USD, trung bình 0.00360 USD/câu, lớn nhất 0.00683.
- Đến chữ đầu tiên (giây): p50 7.9, p95 16.6.
- Tổng thời gian một câu (giây): p50 9.3, p95 18.7.
- Số lần gọi LLM mỗi câu: trung bình 3.33.

## Token: ước lượng so với số thật

- 24 lần gọi luồng. Vào: ước lượng 117446, thật 124503 (thật/ước lượng 1.06). Ra: ước lượng 25732, thật 24860 (thật/ước lượng 0.97).

## Ghi chú (viết tay, không đổi số nào ở trên)

- Đây là báo cáo cuối: chấm đủ 24/24. Bản chấm dở 14/24 giữ ở `test-shipping-frozen-20261209T142350Z-partial.md`, không dùng để trích số. Câu trả lời sinh đúng một lần; phần chấm chạy nhiều đợt vì Cerebras hết hạn mức token trong ngày.
- SHA: lần chạy dùng commit `244750e`. Hậu tố `-dirty` do file log chưa theo dõi và symlink `data/cache`; file được theo dõi không có thay đổi (runner từ chối chạy nếu có). Đã sửa `.gitignore` cho các lần sau (PR #48).
- **Hạn chế đã biết:** `pending_amendments` được dùng ở 0/3 câu nhóm D của test, so với 2/2 trên dev. Cả 3 câu nhóm D không đạt `behavior_ok`. Chưa sửa, và không sửa trước khi báo cáo số này.
- **Đính chính (10/12):** 0/3 và 2/2 không so sánh được, và việc không có ghi chú không phải nguyên nhân: ba câu test hỏi về Điều 139, điều này không nằm trong `pending_amendments.json`. Xem `docs/DESIGN.md` mục 12.3.
- Chi phí cả lần chạy: sinh 0.0864 USD, chấm 0.0528 USD, tổng 0.1392 USD (trần 0.40 USD).

