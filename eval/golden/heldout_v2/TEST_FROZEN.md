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
