# Tập test đóng băng (held-out v2)

- Ngày đóng băng: 2026-12-15.
- Số câu: 46 (`split: "heldout_v2"`), tất cả `verified: true` (6 câu `low` giữ `split: ""`, `verified: false`, nằm ngoài mã băm).
- `corpus_scope`: văn bản hợp nhất Bộ luật Lao động 18/VBHN-VPQH (12/02/2026); không có nghị định hướng dẫn, Luật Bảo hiểm xã hội hay Luật Công nghiệp công nghệ số 71/2025/QH15.

## Mã băm

Phủ câu hỏi (trừ trường `split`), nhãn và tài liệu đính kèm của 46 câu dưới đây. Tính lại bằng `uv run --project apps/api python scripts/golden_freeze.py --dir eval/golden/heldout_v2`.

sha256: 75e68eedd9c9c2bb7f5cb9546ba5d489d4ac1cea8ff2c9c6860ca3a5bd123f92

## Câu test

- hA01
- hA02
- hA03
- hA04
- hA05
- hA06
- hA07
- hA08
- hA09
- hA10
- hA11
- hA12
- hA13
- hA14
- hA17
- hA18
- hB01
- hB02
- hB03
- hB04
- hB05
- hB06
- hB07
- hB08
- hC01
- hC02
- hC03
- hC04
- hC05
- hC06
- hC07
- hD03
- hD04
- hD06
- hE01
- hE02
- hE03
- hE04
- hE05
- hE06
- hE07
- hE08
- hE09
- hE10
- hE11
- hE12

## Nhật ký thay đổi

| Ngày | Câu | Thay đổi và lý do |
|---|---|---|
| 2026-12-15 | 46 câu `split: "heldout_v2"` | Đóng băng lần đầu (mở rộng `golden_freeze.py` và `check_golden.py --dir eval/golden/heldout_v2` để kiểm mã băm). |

## Kết quả lần chạy duy nhất (v2, held-out)

Chạy ngày 2026-12-16 (UTC 11:47 đến 12:01, ngoài giờ cao điểm), git `6b895db`, profile `shipping_v2`, prompt `answer-v4`, sinh `deepseek-flash`, embedder `@cf/baai/bge-m3`, không rerank, judge `cerebras/gpt-oss-120b`. Báo cáo: [`heldout_v2-shipping-v2-frozen-20261216T120126Z.md`](../../reports/heldout_v2-shipping-v2-frozen-20261216T120126Z.md). Không chạy lại phần sinh.

| nhóm | n | behavior_ok | điểm mềm | citations_ok |
|---|---|---|---|---|
| A | 16 | 16/16 | 0,906 | 16/16 |
| B | 8 | 8/8 | 0,865 | 8/8 |
| C | 7 | 7/7 | 0,798 | 7/7 |
| D | 3 | 3/3 | 0,833 | 3/3 |
| E | 12 | 10/12 | 0,931 | 12/12 |
| tất cả | 46 | 44/46 | 0,884 | 46/46 |

- Đạt tổng thể: 33/46. Khoảng Wilson 95% của behavior_ok: 85,5% đến 98,8% (không tính sai số của judge).
- Nhóm D theo câu (đạt tổng thể): hD03 không đạt (thiếu một ý bắt buộc), hD04 đạt, hD06 đạt; cả ba đúng hành vi.
- Lý do dừng: `enough` 33, `token_budget` 11, `tool_limit` 1, `planner_error` 1 (hE04: phản hồi lập kế hoạch bị cắt ở giới hạn output).
- Số lần gọi LLM mỗi câu: 3,89. Chữ đầu tiên: p50 10,7 giây, p95 20,9 giây. Sinh: 3,80 USD mỗi 1000 câu (ngoài giờ cao điểm, đã trừ giảm giá cache).
- Kiểm tra số liệu nhóm B bằng code: 7/7 khớp; cờ tiền ở câu clarify: 0/3.
- Chi phí: sinh 0,1854 USD (theo sổ phiên), chấm 0,1535 USD.
- Đầu vào judge khác lần chạy v1 (PR #94: thêm dòng "Amended by" trong cited_articles), nên v1 và v2 không được chấm giống hệt nhau. Số v1 (điểm mềm 0,745, behavior_ok 21/24, nhóm D 0/3) giữ nguyên.
- Câu bị loại trước khi đóng băng vì độ tin cậy thấp (6): hA15, hA16, hD02, hD05, hD07, hD08.
