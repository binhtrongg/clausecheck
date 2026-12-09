# Đo trên profile shipping, tập dev

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `none`, prompt `answer-v3`, streaming True. Judge `gpt-oss-120b`, chi phí chấm 0.0685 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). `refuse_unlawful` (q311, q312) chưa được người hiệu chỉnh; hai câu này chưa duyệt. Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 9 | 9/9 | 0.792 | 0 | 9/9 | 0.843 | 0.889 |
| B | 6 | 6/6 | 1.000 | 0 | 6/6 | 0.944 | 0.944 |
| C | 3 | 3/3 | 0.611 | 1 | 3/3 | 0.778 | 0.778 |
| D | 2 | 2/2 | 1.000 | 0 | 2/2 | 1.000 | 1.000 |
| E | 8 | 8/8 | 0.917 | 0 | 8/8 | 1.000 | 1.000 |

## Công cụ

- Nhóm B: 4 lần gọi công cụ tính, 4/6 câu có gọi (q201=1, q202=1, q203=1, q205=1, q207=0, q210=0).
- Nhóm D dùng pending_amendments: 2/2 câu (q213=['pa-2026-52-qh16'], q215=['pa-2026-52-qh16']).
- Chạm trần tool_limit: 15/28 câu ['q021', 'q027', 'q028', 'q034', 'q036', 'q056', 'q060', 'q061', 'q121', 'q210', 'q215', 'q305', 'q306', 'q307', 'q312'].

## Chi phí và độ trễ

- Chi phí thật (sinh câu trả lời): 0.1067 USD, trung bình 0.00381 USD/câu, lớn nhất 0.00662.
- Đến chữ đầu tiên (giây): p50 9.7, p95 13.8.
- Tổng thời gian một câu (giây): p50 11.4, p95 16.6.
- Số lần gọi LLM mỗi câu: trung bình 3.32.

## Token: ước lượng so với số thật

- 28 lần gọi luồng. Vào: ước lượng 146925, thật 150363 (thật/ước lượng 1.02). Ra: ước lượng 35445, thật 32982 (thật/ước lượng 0.93).
