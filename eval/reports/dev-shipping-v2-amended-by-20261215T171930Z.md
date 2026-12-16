Judge: `cerebras/gpt-oss-120b`

# Đo trên profile shipping, tập dev

Git: `7b7e7bd-dirty`, agent: shipping_v2 profile (chưa đo trên test), planner=False, tool_step_reasoning=default: plan-v0.

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `none`, prompt `answer-v4`, streaming True. Judge `cerebras/gpt-oss-120b`, chi phí chấm 0.0982 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). `refuse_unlawful` (q311, q312) chưa được người hiệu chỉnh; hai câu này chưa duyệt. Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Tổng

- Câu có câu trả lời: 33/33; được chấm: 33.
- Điểm mềm: 0.928; behavior_ok: 32/33; đạt tổng thể: 26/33.
- Recall@5 của xếp hạng dense: 0.670; recall của ngữ cảnh đưa vào câu trả lời: 0.929 (câu có nhãn điều luật).
- Chi phí sinh mỗi 1000 câu: 3.83 USD; câu chạm trần tool_limit: 7/33.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 9 | 9/9 | 0.958 | 0 | 8/9 | 0.917 | 0.944 |
| B | 6 | 6/6 | 1.000 | 1 | 6/6 | 0.944 | 0.944 |
| C | 3 | 2/3 | 0.667 | 2 | 3/3 | 0.722 | 0.722 |
| D | 7 | 7/7 | 1.000 | 1 | 5/7 | 1.000 | 1.000 |
| E | 8 | 8/8 | 0.875 | 0 | 8/8 | 1.000 | 1.000 |

## Công cụ

- Nhóm B: 4 lần gọi công cụ tính, 4/6 câu có gọi (q201=1, q202=1, q203=1, q205=1, q207=0, q210=0).
- Nhóm D dùng pending_amendments: 4/7 câu (q213=['pa-2026-52-qh16'], q215=['pa-2026-52-qh16'], q217=[], q218=[], q219=[], q220=['pa-2026-52-qh16'], q221=['pa-2026-52-qh16']).
- Chạm trần tool_limit: 7/33 câu ['q027', 'q034', 'q036', 'q056', 'q306', 'q312', 'q217'].

## Chi phí và độ trễ

- Chi phí thật (sinh câu trả lời): 0.1263 USD, trung bình 0.00383 USD/câu, lớn nhất 0.00828.
- Đến chữ đầu tiên (giây): p50 10.0, p95 15.8.
- Tổng thời gian một câu (giây): p50 11.6, p95 18.4.
- Số lần gọi LLM mỗi câu: trung bình 3.88.

## Token: ước lượng so với số thật

- 34 lần gọi luồng. Vào: ước lượng 237250, thật 244331 (thật/ước lượng 1.03). Ra: ước lượng 49354, thật 50010 (thật/ước lượng 1.01).
