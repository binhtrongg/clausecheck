# Đo trên profile shipping, tập test

Git: `244750e-dirty`, agent: shipping profile, planner=False, tool_step_reasoning=default: plan-v0.

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `none`, prompt `answer-v3`, streaming True. Judge `gpt-oss-120b`, chi phí chấm 0.0252 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). `refuse_unlawful` (q311, q312) chưa được người hiệu chỉnh; hai câu này chưa duyệt. Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Tổng

- Câu có câu trả lời: 24/24; được chấm: 14.
- Điểm mềm: 0.789; behavior_ok: 13/14; đạt tổng thể: 9/14.
- Recall@5 của xếp hạng dense: 0.576; recall của ngữ cảnh đưa vào câu trả lời: 0.844 (câu có nhãn điều luật).
- Chi phí sinh mỗi 1000 câu: 3.60 USD; câu chạm trần tool_limit: 12/24.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 6 | 4/4 | 0.750 | 0 | 4/4 | 0.883 | - |
| B | 4 | 2/2 | 0.812 | 0 | 1/2 | 1.000 | - |
| C | 7 | 3/3 | 0.917 | 0 | 3/3 | 0.704 | - |
| D | 3 | 0/1 | 0.000 | 0 | 1/1 | 1.000 | - |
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
