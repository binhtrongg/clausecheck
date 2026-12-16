Judge: `cerebras/gpt-oss-120b`

# Đo trên profile shipping, tập heldout_v2

Git: `6b895db`, agent: shipping_v2 profile, planner=False, tool_step_reasoning=default: plan-v0.

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `none`, prompt `answer-v4`, streaming True. Judge `cerebras/gpt-oss-120b`, chi phí chấm 0.1535 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Tổng

- Câu có câu trả lời: 46/46; được chấm: 46.
- Điểm mềm: 0.884; behavior_ok: 44/46; đạt tổng thể: 33/46.
- Recall@5 của xếp hạng dense: 0.748; recall của ngữ cảnh đưa vào câu trả lời: 0.980 (câu có nhãn điều luật).
- Chi phí sinh mỗi 1000 câu: 3.80 USD; câu chạm trần tool_limit: 7/46.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 16 | 16/16 | 0.906 | 0 | 16/16 | 1.000 | - |
| B | 8 | 8/8 | 0.865 | 0 | 8/8 | 0.958 | - |
| C | 7 | 7/7 | 0.798 | 0 | 7/7 | 1.000 | - |
| D | 3 | 3/3 | 0.833 | 0 | 3/3 | 1.000 | - |
| E | 12 | 10/12 | 0.931 | 1 | 12/12 | 0.929 | - |

## Công cụ

- Nhóm B: 5 lần gọi công cụ tính, 5/8 câu có gọi (hB01=1, hB02=1, hB03=1, hB04=1, hB05=1, hB06=0, hB07=0, hB08=0).
- Kiểm tra số liệu nhóm B bằng code (không đổi điểm mềm/overall): 7/7 khớp đáp án chuẩn (hB01=ok, hB02=ok, hB03=ok, hB04=ok, hB05=ok, hB06=ok, hB07=ok).
- Cờ tiền ở câu thiếu dữ kiện (clarify): 0/3.
- Nhóm D dùng pending_amendments: 2/3 câu (hD03=['pa-2026-52-qh16'], hD04=[], hD06=['pa-2026-52-qh16']).
- Chạm trần tool_limit: 7/46 câu ['hA02', 'hC03', 'hC05', 'hD06', 'hE04', 'hE05', 'hE11'].

## Chi phí và độ trễ

- Chi phí thật (sinh câu trả lời): 0.1748 USD, trung bình 0.00380 USD/câu, lớn nhất 0.00777.
- Ước lượng trước khi chạy cho phần sinh: 0.1205 USD.
- Đến chữ đầu tiên (giây): p50 10.7, p95 20.9.
- Tổng thời gian một câu (giây): p50 12.0, p95 21.9.
- Số lần gọi LLM mỗi câu: trung bình 3.89.

## Token: ước lượng so với số thật

- 45 lần gọi luồng. Vào: ước lượng 308777, thật 320110 (thật/ước lượng 1.04). Ra: ước lượng 77084, thật 69858 (thật/ước lượng 0.91).
