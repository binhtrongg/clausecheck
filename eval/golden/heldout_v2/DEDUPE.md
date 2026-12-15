# Loại trùng (held-out v2)

Đối chiếu 52 câu ứng viên với toàn bộ 102 câu trong `eval/golden/questions.jsonl` (gồm `dev`, test đóng băng, câu chưa chia tập và câu `dropped`), bằng `scripts/golden_dedupe.py` (cosine TF-IDF trên từ đơn và cặp từ, đã bỏ dấu). Ngưỡng báo cáo 0,30. Công cụ chỉ để sàng: người quyết định cặp nào là trùng. Chạy lại:

```
uv run --project apps/api python scripts/golden_dedupe.py eval/golden/heldout_v2
```

Mã bài gốc của 19 câu lấy từ diễn đàn (lưu trong `private/`, không ở đây) cũng được đối chiếu với danh sách URL đã dùng trong `private/full_questions_with_url.jsonl`: không bài nào đã dùng.

## Đã loại hoặc thay (cosine từ 0,50)

| Ứng viên | Gần với | Cosine | Xử lý |
|---|---|---|---|
| hB03 (làm thêm Chủ nhật, 5 giờ) | q204 (test đóng băng, làm thêm Chủ nhật) | 0,58 | Loại, thay bằng câu làm thêm ngày lễ cho người hưởng lương ngày. |
| hB08 (câu thiếu dữ kiện viết lộn xộn) | q209 (test đóng băng) | 0,55 | Loại, thay bằng câu thiếu dữ kiện về trợ cấp mất việc làm, viết sạch. |
| hD01 (con thứ hai, mốc 01/07/2026) | q211 (test đóng băng) | 0,52 | Loại. Điều 139 vẫn còn hD02 (sinh đôi), góc hỏi khác. |

## Giữ lại nhưng ghi nhận gần giống (0,30 đến dưới 0,50)

| Ứng viên | Gần với | Cosine | Nhận xét |
|---|---|---|---|
| hB02 | q202 (dev) | 0,44 | Cùng mẫu trợ cấp mất việc làm, khác số năm, lương, thời gian bảo hiểm. |
| hB01 | q201 (dev) | 0,40 | Cùng mẫu trợ cấp thôi việc, khác căn cứ (hết hạn hợp đồng) và số liệu. |
| hD02 | q211 (test) | 0,39 | Cùng điều luật (139), khác tình huống (sinh đôi lần đầu). |
| hA04 | q202 (dev) | 0,36 | Câu hỏi khái niệm, không tính số. |
| hB05 | q206 (test) | 0,36 | Cùng mẫu phép năm theo tháng, khác đối tượng (chưa thành niên, 14 ngày). |
| hB06 | q207 (dev) | 0,32 | Cùng mẫu lương thử việc 85%, khác số liệu. |
| hC05 | q308 (test) | 0,32 | Cùng chủ đề sa thải, khác lý do và tài liệu. |

Câu nhóm B dùng mẫu tính toán giống `dev` (`q201`, `q202`, `q205`, `q207`) và `test` (`q206`) là có chủ ý: công thức của luật chỉ có vài dạng. Nếu bạn muốn held-out không trùng mẫu thì bỏ hoặc thay `hB01`, `hB02`, `hB04`, `hB05`, `hB06` (lưu ý bỏ hết không thay sẽ làm nhóm B còn dưới 5 câu).

## Trùng chủ đề (không tính được bằng cosine)

Các điều luật 137 khoản 3 (`hA05`, `hA16`, `hC04`), 107 (`hA02`, `hA07`, `hA11`, `hC03`), 46 (`hA09`, `hB01`, `hE08`), 47 (`hA04`, `hB02`, `hB08`, trong đó `hA04 ↔ hB02` cosine `0,34`), 41 (`hA17`, `hB07`, `hC04`, `hE02`, `hE10`), 113 (`hA03`, `hA12`, `hB04`, `hB05`) và 125 (`hA02`, `hA03`, `hC05`, `hE11`) xuất hiện ở nhiều câu của chính tập này. Đó là chủ đề hay được hỏi nên tôi giữ, nhưng điểm của chúng không độc lập với nhau.
