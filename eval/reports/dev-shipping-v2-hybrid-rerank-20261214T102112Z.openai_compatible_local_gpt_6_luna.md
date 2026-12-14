Judge: `openai_compatible@local/gpt-6-luna`

# Đo trên profile shipping, tập dev

Git: `1353043-dirty`, agent: shipping_v2 profile (chưa đo trên test), planner=False, tool_step_reasoning=default: plan-v0.

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `@cf/baai/bge-reranker-base`, prompt `answer-v3`, streaming True. Judge `openai_compatible@local/gpt-6-luna`, chi phí chấm 0.0000 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). `refuse_unlawful` (q311, q312) chưa được người hiệu chỉnh; hai câu này chưa duyệt. Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Tổng

- Câu có câu trả lời: 28/28; được chấm: 28.
- Điểm mềm: 0.823; behavior_ok: 25/28; đạt tổng thể: 21/28.
- Recall@5 của xếp hạng dense: 0.644; recall của ngữ cảnh đưa vào câu trả lời: 0.871 (câu có nhãn điều luật).
- Chi phí sinh mỗi 1000 câu: 4.17 USD; câu chạm trần tool_limit: 7/28.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 9 | 8/9 | 0.764 | 0 | 3/9 | 0.852 | 0.870 |
| B | 6 | 6/6 | 1.000 | 0 | 5/6 | 0.944 | 0.944 |
| C | 3 | 2/3 | 0.500 | 1 | 2/3 | 0.611 | 0.611 |
| D | 2 | 2/2 | 1.000 | 0 | 2/2 | 1.000 | 1.000 |
| E | 8 | 7/8 | 0.833 | 0 | 5/8 | 1.000 | 1.000 |

## Công cụ

- Nhóm B: 4 lần gọi công cụ tính, 4/6 câu có gọi (q201=1, q202=1, q203=1, q205=1, q207=0, q210=0).
- Nhóm D dùng pending_amendments: 2/2 câu (q213=['pa-2026-52-qh16'], q215=['pa-2026-52-qh16']).
- Chạm trần tool_limit: 7/28 câu ['q034', 'q036', 'q056', 'q306', 'q307', 'q311', 'q312'].

## Chi phí và độ trễ

- Chi phí thật (sinh câu trả lời): 0.1168 USD, trung bình 0.00417 USD/câu, lớn nhất 0.00824.
- Đến chữ đầu tiên (giây): p50 13.4, p95 19.3.
- Tổng thời gian một câu (giây): p50 14.9, p95 21.8.
- Số lần gọi LLM mỗi câu: trung bình 3.89.

## Token: ước lượng so với số thật

- 28 lần gọi luồng. Vào: ước lượng 195719, thật 200624 (thật/ước lượng 1.03). Ra: ước lượng 40513, thật 41402 (thật/ước lượng 1.02).
