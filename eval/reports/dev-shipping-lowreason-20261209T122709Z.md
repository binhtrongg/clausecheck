# Đo trên profile shipping, tập dev

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `none`, prompt `answer-v3`, streaming True. Judge `gpt-oss-120b`, chi phí chấm 0.0642 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). `refuse_unlawful` (q311, q312) chưa được người hiệu chỉnh; hai câu này chưa duyệt. Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 9 | 8/9 | 0.843 | 0 | 9/9 | 0.815 | 0.870 |
| B | 6 | 6/6 | 0.875 | 0 | 6/6 | 0.861 | 0.861 |
| C | 3 | 2/3 | 0.611 | 1 | 3/3 | 0.611 | 0.611 |
| D | 2 | 2/2 | 1.000 | 0 | 2/2 | 1.000 | 1.000 |
| E | 8 | 8/8 | 0.917 | 0 | 8/8 | 1.000 | 1.000 |

## Công cụ

- Nhóm B: 4 lần gọi công cụ tính, 4/6 câu có gọi (q201=1, q202=1, q203=1, q205=1, q207=0, q210=0).
- Nhóm D dùng pending_amendments: 2/2 câu (q213=['pa-2026-52-qh16'], q215=['pa-2026-52-qh16']).
- Chạm trần tool_limit: 19/28 câu ['q021', 'q027', 'q028', 'q034', 'q036', 'q040', 'q042', 'q056', 'q060', 'q061', 'q121', 'q207', 'q210', 'q215', 'q305', 'q306', 'q307', 'q311', 'q312'].

## Chi phí và độ trễ

- Chi phí thật (sinh câu trả lời): 0.1075 USD, trung bình 0.00384 USD/câu, lớn nhất 0.00627.
- Đến chữ đầu tiên (giây): p50 7.6, p95 14.1.
- Tổng thời gian một câu (giây): p50 8.9, p95 17.4.
- Số lần gọi LLM mỗi câu: trung bình 3.64.

## Token: ước lượng so với số thật

- 28 lần gọi luồng. Vào: ước lượng 147850, thật 151940 (thật/ước lượng 1.03). Ra: ước lượng 34132, thật 34659 (thật/ước lượng 1.02).
