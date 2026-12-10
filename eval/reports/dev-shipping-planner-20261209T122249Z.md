# Đo trên profile shipping, tập dev

Git: `cb17d22-dirty`, agent: shipping profile, planner=True, tool_step_reasoning=default: plan-v0.

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `none`, prompt `answer-v3`, streaming True. Judge `gpt-oss-120b`, chi phí chấm 0.0782 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). `refuse_unlawful` (q311, q312) chưa được người hiệu chỉnh; hai câu này chưa duyệt. Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Tổng

- Câu có câu trả lời: 28/28; được chấm: 28.
- Điểm mềm: 0.759; behavior_ok: 27/28; đạt tổng thể: 15/28.
- Recall@5 của xếp hạng dense: 0.595; recall của ngữ cảnh đưa vào câu trả lời: 0.746 (câu có nhãn điều luật).
- Chi phí sinh mỗi 1000 câu: 2.17 USD; câu chạm trần tool_limit: 0/28.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 9 | 8/9 | 0.667 | 0 | 9/9 | 0.787 | 0.870 |
| B | 6 | 6/6 | 0.903 | 0 | 5/6 | 0.917 | 0.917 |
| C | 3 | 3/3 | 0.500 | 2 | 3/3 | 0.611 | 0.611 |
| D | 2 | 2/2 | 1.000 | 0 | 2/2 | 1.000 | 1.000 |
| E | 8 | 8/8 | 0.792 | 0 | 8/8 | 0.000 | 0.000 |

## Công cụ

- Nhóm B: 0 lần gọi công cụ tính, 0/6 câu có gọi (q201=0, q202=0, q203=0, q205=0, q207=0, q210=0).
- Nhóm D dùng pending_amendments: 2/2 câu (q213=['pa-2026-52-qh16'], q215=['pa-2026-52-qh16']).
- Chạm trần tool_limit: 0/28 câu [].

## Chi phí và độ trễ

- Chi phí thật (sinh câu trả lời): 0.0607 USD, trung bình 0.00217 USD/câu, lớn nhất 0.00344.
- Đến chữ đầu tiên (giây): p50 7.9, p95 14.8.
- Tổng thời gian một câu (giây): p50 9.6, p95 15.9.
- Số lần gọi LLM mỗi câu: trung bình 2.00.

## Token: ước lượng so với số thật

- 28 lần gọi luồng. Vào: ước lượng 129361, thật 133096 (thật/ước lượng 1.03). Ra: ước lượng 33035, thật 38585 (thật/ước lượng 1.17).
