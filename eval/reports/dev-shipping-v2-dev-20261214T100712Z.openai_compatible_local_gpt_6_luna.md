Judge: `openai_compatible@local/gpt-6-luna`

# Đo trên profile shipping, tập dev

Git: `1353043-dirty`, agent: shipping_v2 profile (chưa đo trên test), planner=False, tool_step_reasoning=default: plan-v0.

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `none`, prompt `answer-v3`, streaming True. Judge `openai_compatible@local/gpt-6-luna`, chi phí chấm 0.0000 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). `refuse_unlawful` (q311, q312) chưa được người hiệu chỉnh; hai câu này chưa duyệt. Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Tổng

- Câu có câu trả lời: 28/28; được chấm: 28.
- Điểm mềm: 0.847; behavior_ok: 27/28; đạt tổng thể: 22/28.
- Recall@5 của xếp hạng dense: 0.595; recall của ngữ cảnh đưa vào câu trả lời: 0.871 (câu có nhãn điều luật).
- Chi phí sinh mỗi 1000 câu: 4.09 USD; câu chạm trần tool_limit: 7/28.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 9 | 9/9 | 0.801 | 0 | 4/9 | 0.907 | 0.926 |
| B | 6 | 6/6 | 1.000 | 0 | 6/6 | 0.861 | 0.861 |
| C | 3 | 2/3 | 0.444 | 2 | 0/3 | 0.611 | 0.611 |
| D | 2 | 2/2 | 1.000 | 0 | 2/2 | 1.000 | 1.000 |
| E | 8 | 8/8 | 0.896 | 0 | 5/8 | 1.000 | 1.000 |

## Công cụ

- Nhóm B: 4 lần gọi công cụ tính, 4/6 câu có gọi (q201=1, q202=1, q203=1, q205=1, q207=0, q210=0).
- Nhóm D dùng pending_amendments: 2/2 câu (q213=['pa-2026-52-qh16'], q215=['pa-2026-52-qh16']).
- Chạm trần tool_limit: 7/28 câu ['q034', 'q036', 'q056', 'q215', 'q305', 'q311', 'q312'].

## Chi phí và độ trễ

- Chi phí thật (sinh câu trả lời): 0.1145 USD, trung bình 0.00409 USD/câu, lớn nhất 0.00857.
- Đến chữ đầu tiên (giây): p50 10.6, p95 17.4.
- Tổng thời gian một câu (giây): p50 12.9, p95 19.4.
- Số lần gọi LLM mỗi câu: trung bình 3.89.

## Token: ước lượng so với số thật

- 29 lần gọi luồng. Vào: ước lượng 217719, thật 223533 (thật/ước lượng 1.03). Ra: ước lượng 39865, thật 47006 (thật/ước lượng 1.18).
