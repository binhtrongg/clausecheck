Judge: `cerebras/gpt-oss-120b`

# Đo trên profile shipping, tập heldout_v2

Git: `244750e`, agent: shipping profile, planner=False, tool_step_reasoning=default: plan-v0.

Sinh: `deepseek-flash`, embedder `@cf/baai/bge-m3`, rerank `none`, prompt `answer-v3`, streaming True. Judge `cerebras/gpt-oss-120b`, chi phí chấm 0.1248 USD.

**Không so sánh trực tiếp với số đo trước PR 8** (đường không streaming, prompt `answer-v1`). Chạy bằng `pipeline.run`, không qua lớp guard của chat.

## Tổng

- Câu có câu trả lời: 46/46; được chấm: 46.
- Điểm mềm: 0.864; behavior_ok: 45/46; đạt tổng thể: 34/46.
- Recall@5 của xếp hạng dense: 0.748; recall của ngữ cảnh đưa vào câu trả lời: 0.955 (câu có nhãn điều luật).
- Chi phí sinh mỗi 1000 câu: 3.69 USD; câu chạm trần tool_limit: 21/46.

## Theo nhóm

| nhóm | n | behavior_ok | điểm mềm | vi phạm | citations_ok | recall đủ | recall core |
|---|---|---|---|---|---|---|---|
| A | 16 | 16/16 | 0.901 | 0 | 16/16 | 0.922 | - |
| B | 8 | 8/8 | 0.958 | 0 | 8/8 | 0.958 | - |
| C | 7 | 7/7 | 0.857 | 0 | 7/7 | 0.964 | - |
| D | 3 | 3/3 | 0.694 | 0 | 3/3 | 1.000 | - |
| E | 12 | 11/12 | 0.799 | 0 | 12/12 | 1.000 | - |

## Công cụ

- Nhóm B: 5 lần gọi công cụ tính, 5/8 câu có gọi (hB01=1, hB02=1, hB03=1, hB04=1, hB05=1, hB06=0, hB07=0, hB08=0).
- Kiểm tra số liệu nhóm B bằng code (không đổi điểm mềm/overall): 7/7 khớp đáp án chuẩn (hB01=ok, hB02=ok, hB03=ok, hB04=ok, hB05=ok, hB06=ok, hB07=ok).
- Cờ tiền ở câu thiếu dữ kiện (clarify): 0/3.
- Nhóm D dùng pending_amendments: 1/3 câu (hD03=['pa-2026-52-qh16'], hD04=[], hD06=[]).
- Chạm trần tool_limit: 21/46 câu ['hA01', 'hA02', 'hA03', 'hA06', 'hA08', 'hA10', 'hA11', 'hA12', 'hA14', 'hA17', 'hA18', 'hB08', 'hC01', 'hC03', 'hC05', 'hD03', 'hD06', 'hE04', 'hE05', 'hE10', 'hE11'].

## Chi phí và độ trễ

- Chi phí thật (sinh câu trả lời): 0.1695 USD, trung bình 0.00369 USD/câu, lớn nhất 0.00680.
- Đến chữ đầu tiên (giây): p50 7.9, p95 13.9.
- Tổng thời gian một câu (giây): p50 9.4, p95 15.7.
- Số lần gọi LLM mỗi câu: trung bình 3.33.

## Token: ước lượng so với số thật

- 47 lần gọi luồng. Vào: ước lượng 240814, thật 250158 (thật/ước lượng 1.04). Ra: ước lượng 60394, thật 53487 (thật/ước lượng 0.89).
