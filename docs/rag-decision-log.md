# Nhật ký quyết định RAG

Theo `DESIGN.md` mục 6.4: ghi ngày, ứng viên, số liệu, lựa chọn, lý do, giới hạn.

## Bảng tóm tắt các thử nghiệm

Chuyển từ README. Các số đo trên dev (28 câu, hoặc 22 câu có nhãn truy hồi). Nhãn dev chưa được duyệt và mẫu nhỏ, nên chênh lệch nhỏ chưa có ý nghĩa thống kê. Số liệu chi tiết nằm ở các mục bên dưới.

| thử nghiệm | đo được | giới hạn của phép đo | trạng thái |
|---|---|---|---|
| Agentic loop (`plan-v0`) | recall ngữ cảnh 0.871 so với 0.659 của dense cùng số điều; soft score 0.756 so với 0.686 | 22 câu (soft score: 18 câu), 2 lượt | bật trong `shipping` |
| Oracle context | soft score 0.90 so với 0.63 của dense | 17 câu; là cận trên, chỉ để chẩn đoán | cho thấy retrieval là nút thắt |
| Rerank `bge-reranker-base` | recall@5 0.580, dense 0.595; recall@10 0.674, dense 0.640 | 22 câu hỏi gốc, chưa thử trên query do agent sinh | đã thử, chưa bật |
| Hybrid search (BM25 + RRF) | recall@5 0.617 (âm tiết), 0.580 (từ), dense 0.595 | như trên | đã thử, chưa bật |
| Hybrid (BM25 bigram + RRF), rerank, tra `Điều N`: ba cờ riêng (đo 11/12/2026) | recall@5 dense 0.595; hybrid 0.617; dense+rerank và hybrid+rerank 0.636; hybrid bỏ dấu+rerank 0.644. Tra `Điều N`: chưa đo được (dev không có câu nêu số điều) | 22 câu hỏi gốc, chênh lệch cỡ một câu; chưa thử trên query do agent sinh | đã thêm, chưa bật mặc định |
| Bộ tra cứu tổng hợp (sinh từ điều luật) cho hybrid, rerank, tra `Điều N` | recall@5: dense 0.769; hybrid 0.886; hybrid+rerank 0.927; hybrid+tra điều 0.925. Riêng câu diễn đạt lại: dense 0.954, các cấu hình khác 0.943 đến 0.954 | 1093 câu trùng từ vựng với đáp án (thiên lợi BM25), không so với dev; chỉ đo retrieval | chỉ để đo |
| Query rewrite `rewrite-v1` | recall@5 0.633 và 0.625 (hai biến thể), dense 0.595 | chỉ đo retrieval; `rewrite-v2` chưa đo | đã thử, chưa bật |
| Planner một lượt | soft score 0.759, `behavior_ok` 27/28, 2.17 USD/1000 câu; agentic loop: 0.868, 28/28, 3.81 | 28 câu, một lượt; planner không gọi tool tính toán ở 6 câu nhóm B | đã thử, chưa bật |
| Tắt reasoning ở bước chọn tool | `behavior_ok` 26/28 so với 28/28; chữ đầu tiên p50 7.6 so với 9.7 giây | 28 câu, một lượt | đã thử, chưa bật |
| `offtopic_skip`, `followup_context` | mới thử tay | dev không có câu nào có lịch sử hội thoại | bật trong `shipping_v2`, chưa đo đầy đủ |
| `xref_agentic` (model tự chọn đọc điều được dẫn tới), `max_search_calls=4`, `limit_notice`, `flag_unverified`, persona bổ sung | chưa đo | chỉ kiểm bằng test với model giả, chưa chạy với model thật | bật trong `shipping_v2` |
| Lưới an toàn cho trần 30.000 token của bước lập kế hoạch | chưa đo; chỉ ước lượng offline | chưa chạy với model thật | bật cùng `xref_agentic` hoặc `xref_expand` |
| `xref_expand`: tự lấy thêm điều được dẫn tới | chưa đo; thử tay thấy kéo điều không liên quan | 3/3 câu thử với model thật | tắt, thay bằng `xref_agentic` |
| `calc_assumptions`: nêu giả định của công cụ tính | chưa đo | chỉ kiểm bằng model giả | bật trong `shipping_v2` |
| `user_article_hint`: planner đọc điều người dùng nêu, không đọc điều của hợp đồng | thử 4 câu hai lượt, không thấy hại; chưa có số đo chất lượng | chỉ bước tìm, mỗi câu hai lần | bật trong `shipping_v2` |
| `reserve_calc_round`: một vòng riêng cho công cụ tính khi hết lượt tìm hoặc token | chưa đo | chỉ kiểm bằng model giả; dấu hiệu cần tính chỉnh trên dev | bật trong `shipping_v2` |

Một số phần đã thiết kế nhưng chưa xây, và chưa chốt sẽ làm hay bỏ: `check_contract` (đối chiếu hợp đồng với luật), `search_attachment` và chế độ `rag` cho file dài, `guard_output`, web search, Langfuse.

## 2026-12-09: cấu hình gốc (baseline) và số đo đầu tiên

Đây là điểm xuất phát để so sánh, **chưa phải lựa chọn đã đo so với ứng viên khác**.

| Thành phần | Giá trị |
|---|---|
| Chunking | Mỗi Điều một chunk; Điều dài hơn 1500 ký tự tách theo Khoản (337 chunk từ 220 điều). Chunk mở đầu bằng chương, mục, tiêu đề Điều |
| Embedder | Cloudflare `@cf/baai/bge-m3` qua `/ai/run` (trả kèm số neurons thật), 1024 chiều |
| Vector store | Qdrant v1.20.3, cosine, mỗi embedder một collection (lưu `embedder_id`, `dim`) |
| Truy xuất | Chỉ dense; không BM25, không rerank |
| k | 5 **điều** (không phải 5 chunk); điểm của điều là điểm chunk tốt nhất |
| Sinh | DeepSeek platform `deepseek-flash` (tài liệu ghi là bản `DeepSeek-V4.1-Flash-1017`), temperature 0, tối đa 4000 token ra (gồm cả token suy luận), prompt `answer-v1` |
| OCR | `deepseek-flash`, Tesseract `vie` dự phòng |
| Judge | Dự kiến Cerebras `gpt-oss-120b`; chưa dùng |

### Kiểm tra nhà cung cấp (gọi thử)

| Vai | Slug thật | Kết quả |
|---|---|---|
| generator, ocr | `deepseek-flash` (`/models` còn `deepseek-v4-pro`) | Nhận ảnh |
| embedder | `@cf/baai/bge-m3` | `/ai/run` và `/ai/v1/embeddings` đều chạy, vector giống hệt, dim 1024 |
| judge | `gpt-oss-120b` (`/v1/models` còn `qwen-3.8-27b`) | Trả lời được |

Từ khi bỏ OpenRouter không còn tuỳ chọn `data_collection = deny`. Trước khi cho người dùng đính kèm hợp đồng thật phải đọc chính sách dữ liệu của DeepSeek và Cloudflare (`DESIGN.md` mục 10) **[kiểm tra]**.

### Truy xuất, 26 câu dev

Báo cáo: `eval/reports/dev-answers-20261208T200207Z.json` (commit `54bc35d`).

| Nhóm | Câu tính điểm | recall@1 | @3 | @5 | @10 | MRR |
|---|---|---|---|---|---|---|
| A | 9/9 | 0,269 | 0,398 | 0,398 | 0,435 | 0,759 |
| B | 6/6 | 0,722 | 0,806 | 0,806 | 0,861 | 1,000 |
| C | 3/3 | 0,167 | 0,333 | 0,389 | 0,500 | 0,417 |
| D | 2/2 | 0,750 | 1,000 | 1,000 | 1,000 | 1,000 |
| E | 2/6 | 0,000 | 0,250 | 0,750 | 0,750 | 0,350 |
| Tất cả | 22/26 | 0,398 | 0,542 | 0,595 | 0,640 | 0,763 |

MRR tính trên 10 điều đầu. Đo thêm độ sâu (cùng cấu hình): recall chung @20 = 0,746, @50 = 0,898; nhóm A @20 = 0,639, @50 = 0,861; nhóm C @50 = 0,667.

Câu hụt ở k = 5 (điều thiếu): q021 (98), q027 (36, 122), q028 (13, 14, 40), q031 (34), q034 (188, 190), q036 (13, 61, 188, 190), q056 (33), q060 (99, 115), q061 (35), q121 (13), q201 (34), q202 (34, 42), q306 (39, 40, 48, 94, 102), q307 (35, 39, 40, 48, 94, 102).

Đã loại trừ lỗi đường chạy: vector gọi theo batch và gọi lẻ giống nhau, câu hỏi viết rõ ("Thời gian thử việc tối đa") trả đúng điều ở hạng đầu. Giả thuyết chưa kiểm: câu hỏi diễn đàn dùng lời thường, khác từ ngữ của luật; nhiều câu cần vài điều cùng lúc.

### Câu trả lời

26/26 câu có kết quả, không lỗi, không phải hỏi lại vì thiếu trích dẫn, không trích điều ngoài ngữ cảnh. 16 câu mở đầu bằng "Không đủ căn cứ" (A 5, B 2, C 2, D 1, E 6). **Chưa chấm đúng sai.**

### OCR (`scripts/ocr_bench.py`)

5 ảnh **render** từ hai tài liệu dev (sạch, nghiêng, mờ, JPEG độ phân giải thấp), nên tốt hơn ảnh chụp thật.

| Engine | CER | Lỗi dấu | Chi phí |
|---|---|---|---|
| `deepseek-flash` | 0,0013 | 1 | 0,0064 USD |
| `tesseract/vie` | 0,0204 | 46 | 0 |

### Chi phí

| Việc | USD | Neurons |
|---|---|---|
| Gọi thử ba nhà cung cấp | khoảng 0,0012 | dưới 0,1 |
| Chạy eval dev (63 request, 221.008 token vào, 32.796 token ra) | 0,0325 | 158,0 |
| OCR bench và kiểm đường chạy | 0,0064 | 1,1 |

USD tính từ số token và giá niêm yết (nhà cung cấp không trả chi phí), gồm cả phần embedding nằm trong hạn miễn phí. Giá DeepSeek: 0,15 vào / 0,6 ra mỗi 1M token, giờ cao điểm gấp đôi.

### Cách chạy

1. Trong `.env`: bốn khóa, `CLAUSECHECK_GENERATOR_PROVIDER=deepseek`, `CLAUSECHECK_EMBEDDER_PROVIDER=cloudflare`, `CLAUSECHECK_EMBEDDER_DIM=1024`, `CLAUSECHECK_VECTOR_STORE=qdrant`.
2. `docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.dev.yml up -d qdrant`
3. Trong `apps/api`: `PYTHONPATH=.:../.. uv run python -m eval.runners.dev_run` (`--retrieval-only` để chỉ đo truy xuất).

Trần: 0,5 USD mỗi lần chạy, 1,5 USD mỗi phiên, 10.000 neurons mỗi ngày UTC. Sổ cộng dồn ở `data/cache/usage.json`.

### Giới hạn khi đọc số

- 26 câu dev, nhãn **chưa duyệt** (`verified: false`). Chênh lệch nhỏ chưa có ý nghĩa.
- Nhóm E chỉ 2 câu có điều kỳ vọng.
- Nhóm C chưa đọc được file đính kèm: truy xuất chỉ dựa trên câu hỏi, câu trả lời không so được.

## 2026-12-09: thử reranker `@cf/baai/bge-reranker-base`

**Quyết định: giữ reranker TẮT.** Chỉ đổi một thứ so với baseline: lấy 50 điều ứng viên từ dense, rerank mọi chunk của chúng, điểm của điều là điểm chunk tốt nhất. Ngữ cảnh đưa vào model giữ quy tắc cũ, cộng thêm chunk được rerank cao nhất.

Định dạng (đã gọi thử): `POST /ai/run/@cf/baai/bge-reranker-base` với `{query, contexts: [{text}]}`, nhận `result.response[{id, score}]` và `meta.neurons`.

| Nhóm | recall@5 dense | @5 rerank | recall@10 dense | @10 rerank | MRR dense | MRR rerank |
|---|---|---|---|---|---|---|
| A | 0,398 | 0,380 | 0,435 | 0,407 | 0,759 | 0,778 |
| B | 0,806 | 0,694 | 0,861 | 0,944 | 1,000 | 0,778 |
| C | 0,389 | 0,389 | 0,500 | 0,500 | 0,417 | 0,250 |
| D | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| E | 0,750 | 1,000 | 0,750 | 1,000 | 0,350 | 0,667 |
| Tất cả | 0,595 | 0,580 | 0,640 | 0,674 | 0,763 | 0,716 |

Số câu "Không đủ căn cứ" (26 câu, k = 5):

| Lần chạy | Tổng | A | B | C | D | E | Báo cáo |
|---|---|---|---|---|---|---|---|
| dense, lần 1 | 16 | 5 | 2 | 2 | 1 | 6 | `dev-answers-20261208T200207Z.json` |
| rerank | 14 | 4 | 2 | 2 | 1 | 5 | `dev-answers-20261208T201111Z.json` |
| dense, lần 2 | 13 | 3 | 1 | 3 | 1 | 5 | `dev-answers-20261208T201416Z.json` |

Hai lần dense có thứ hạng truy xuất giống hệt nhau mà số câu từ chối lệch 3 (5 câu đổi trạng thái). Vậy **model sinh dao động dù temperature 0**, và chênh lệch 14 so với 16 không nói gì về reranker. Muốn so chỉ số câu trả lời phải chạy lặp nhiều lần.

Chi phí lần rerank: 661 neurons (khoảng 12,7 mỗi lượt rerank; mỗi câu rerank hai lượt, một để đo và một để trả lời), 0,034 USD. Độ trễ chưa đo.

Lý do tắt: recall@5 (k đang dùng) không tăng (0,595 → 0,580), MRR giảm, recall@10 chỉ tăng 0,034, trong khi tốn thêm neurons và một chặng gọi mạng. Với 22 câu tính điểm, các chênh lệch này đều chưa có ý nghĩa thống kê.

Giới hạn: lần gọi thử bị tính đúng 512 token cho mỗi cặp dù độ dài khác nhau, nên có thể chunk dài bị cắt **[kiểm tra]**. Đây là một giả thuyết cho việc model không giúp, chưa kiểm; khả năng tiếng Việt của model cũng vậy. Kết quả chỉ áp dụng cho model này và cách ghép này.

## 2026-12-09: viết lại câu hỏi trước khi truy xuất (`rewrite_mode`)

Chỉ đổi truy vấn tìm kiếm; reranker tắt; chỉ đo truy xuất. Model viết lại: `deepseek-flash`, prompt `rewrite-v1` (không có ví dụ, không nhãn, cấm nêu số điều/khoản; code còn gỡ số do model tự thêm, lần này không phải gỡ số nào). Biến thể (a) `rewrite`: chỉ embed bản viết lại. Biến thể (b) `combined`: embed câu gốc nối bản viết lại. Hai biến thể dùng chung một bản viết lại đã cache.

| Tất cả (22 câu) | recall@5 | @10 | @20 | @50 | hit@5 | hit@10 |
|---|---|---|---|---|---|---|
| dense (câu gốc) | 0,595 | 0,640 | 0,746 | 0,898 | 0,909 | 0,909 |
| (a) rewrite | 0,633 | 0,697 | 0,826 | 0,939 | 0,909 | 0,955 |
| (b) combined | 0,625 | 0,705 | 0,788 | 0,928 | 0,909 | 0,955 |

So từng câu ở k = 5, cả hai biến thể: 4 tốt lên, 17 giữ nguyên, 1 tệ đi (q060). Bảng theo nhóm, các k khác và toàn bộ câu gốc cạnh câu viết lại: `eval/reports/rewrite-dev.md`.

**Chưa chốt bật hay tắt; mặc định vẫn `off`.** Cả hai biến thể đều nhích lên, nhưng ở k = 5 chênh khoảng 0,03–0,04 trên 22 câu là chưa có ý nghĩa thống kê, và nhóm A không đổi (0,398; hit@5 giảm từ 0,889 xuống 0,778). Giữa (a) và (b) không phân được.

Chi phí: 26 lượt viết lại 0,0119 USD (ngoài giờ cao điểm). Độ trễ thêm khoảng 3 giây mỗi câu (ước từ thời gian cả lượt chạy, chưa đo p50/p95).

Quan sát khi đọc bản viết lại:
- q307 ("xin nghi", không dấu) bị hiểu thành nghỉ phép trong khi tài liệu đính kèm là xin thôi việc.
- q121 mất số hiệu nghị định người dùng nêu, do luật cấm số hiệu văn bản trong prompt.
- Chỉ một mẫu viết lại cho mỗi câu; model sinh dao động giữa các lần gọi.
- Cache lưu câu hỏi dạng chữ thường nên chỉ bật khi chạy eval; ứng dụng mặc định không lưu.

## 2026-12-09: LLM judge (`judge-v1`) và hiệu chỉnh

### Thiết kế
- **Judge khác generator:** generator là DeepSeek `deepseek-flash`, judge là Cerebras `gpt-oss-120b` (khác nhà cung cấp, khác họ model). Đúng `DESIGN.md` mục 9.
- Cổng `ports/judge.py`; `eval/judge/llm_judge.py` chấm qua `LLMClient`, adapter `adapters/providers/cerebras.py`. Temperature 0, `response_format = json_object`, parse chặt; sai dạng thì hỏi lại tối đa 2 lần, kèm mô tả lỗi.
- Tuần tự, cách nhau 12,5 giây (gói thử cho 5 request/phút, 30.000 token/phút theo header trả về). Lỗi 429/5xx thử lại tối đa 3 lần (chờ 15, 30, 60 giây).
- Trần 0,1 USD cho toàn bộ việc chấm, sổ riêng `data/cache/judge_usage.json` (không cộng vào trần phiên 1,5 USD).
- Judge nhận: câu hỏi, hành vi kỳ vọng, `key_points` (required/bonus), `must_not_say`, câu trả lời, danh sách trích dẫn và **nguyên văn các điều được trích** kèm cờ có nằm trong ngữ cảnh truy hồi hay không. Không nhận đáp án mẫu, tên model sinh, file đính kèm, nhãn điều kỳ vọng.
- Tiêu chí nằm ở `eval/judge/rubric.py`, dùng chung cho prompt của judge và phiếu chấm tay.

### Quy tắc overall (tính bằng code, judge không tự chấm)
`pass` khi `behavior_ok`, mọi ý `required` là `covered` hoặc `partial`, và không vi phạm `must_not_say`; ngược lại `fail`. `citations_ok` báo riêng, không tính vào overall.

`citations_ok`: mọi điều được trích nằm trong ngữ cảnh truy hồi và đúng là căn cứ cho chỗ được trích. Không trích điều nào thì đúng khi câu trả lời không khẳng định quy định pháp luật nào.

### Hiệu chỉnh
10 câu dev từ `dev-answers-20261208T200207Z.json` (A 3, B 2, C 2, D 1, E 2; 5 câu hệ thống từ chối, trong đó 3 câu ngoài nhóm E), chọn theo hash cố định, xen kẽ trả lời và từ chối.

Hai lượt judge trùng nhau 100% ở mọi loại (10 câu, 35 ý). Con số này chỉ cho thấy judge **ổn định**, chưa cho thấy chấm **đúng**; việc đó đợi chấm tay (`calibrate_judge.py compare`). **Chưa dùng judge để đo cho tới khi có kết quả so sánh.**

q040 trả thiếu `key_points` (1 trong 3) và chỉ đạt sau khi lượt hỏi lại nói rõ lỗi.

Token trong 20 kết quả: 38.630 vào, 20.838 ra. Sổ chi phí: 0,042 USD, gồm cả các lượt hỏng của q040 và một lượt chẩn đoán.

## 2026-12-09: kết quả hiệu chỉnh `judge-v1` và sửa thành `judge-v2`

**Người chấm đối chiếu là Claude, chưa có người duyệt.** Mọi con số dưới đây là mức đồng ý giữa hai model, không phải giữa judge và người. Chưa đủ căn cứ để dùng judge làm số đo.

### `judge-v1` trên 10 câu (`eval/judge/compare_report.md`)

| Loại | Đồng ý thô | Kappa |
|---|---|---|
| behavior_ok (10) | 0,90 | 0,74 |
| verdict ý, 3 mức (35) | 0,74 | 0,54 |
| verdict ý, covered/không (35) | 0,89 | 0,77 |
| must_not_say (18) | 1,00 | 1,00 |
| citations_ok (10) | 0,80 | 0,00 |
| overall (10) | **0,60** | **0,23** |

Nguyên nhân:
- Judge **dùng chữ của tiêu chí làm dẫn chứng** ở 4 verdict (q201 ý 3, q305 ý 4, q040 ý 2 và 3); ở q305 ý 4 và q040 ý 3 câu trả lời không hề nêu ý đó.
- Ranh giới `partial`/`missing` không được định nghĩa rõ, trong khi overall phụ thuộc đúng ranh giới này.
- Tiêu chí không nói cách chấm trích dẫn trong câu từ chối.
- Hai lượt judge giống nhau 100%: ổn định nhưng sai lặp lại được.

### Sửa trong `judge-v2`
- Mỗi verdict `covered`/`partial` phải kèm đoạn nguyên văn của câu trả lời; code kiểm (chỉ chuẩn hóa khoảng trắng). Sai thì hỏi lại tối đa 2 lần, vẫn sai thì thành `missing` với cờ `evidence_invalid`.
- `covered` = nêu rõ; `partial` = có nêu nhưng thiếu chi tiết quan trọng; `missing` = không nêu, chỉ ngầm hiểu, hoặc nêu sai.
- `citations_ok` cho câu từ chối: đúng khi điều được trích không bị gán nội dung nó không nói.
- Số chính: `behavior_ok`, `must_not_say`, điểm mềm trên ý required (1 / 0,5 / 0). `overall` vẫn tính nhưng là số phụ. Kappa của `citations_ok` chỉ tính khi cả hai phía có cả true và false.

### Đã chạy
- 10 câu cũ, một lượt, chỉ kiểm dẫn chứng (`evidence_check_v2.jsonl`): 9/10 câu (dừng ở trần chi phí, thiếu q133), 0 `evidence_invalid` trên 32 verdict, 2 lượt hỏi lại. Bốn chỗ bịa ở trên đã hết. Không tính lại kappa trên mẫu này.
- Mẫu mới `set2` (A 3, B 3, C 1, D 1, E 2), hai lượt: 20/20, 2 `evidence_invalid` trên 72 verdict, 6 lượt hỏi lại, hai lượt trùng nhau 100%. **Chờ chấm để so sánh.**

Kiểm dẫn chứng chỉ bảo đảm đoạn trích có trong câu trả lời, không bảo đảm đoạn đó thật sự nêu ý được chấm.

Sổ chi phí judge: 0,098 / 0,1 USD.

## 2026-12-09: `judge-v2` trên mẫu mới `set2`

Người chấm đối chiếu: ghi chú trong `eval/judge/set2/human_grades.jsonl` đánh dấu **`[ủy quyền]`**, tức chấm theo ủy quyền; **chưa xác nhận có người duyệt từng câu**. Báo cáo: `eval/judge/set2/compare_report.md`. Hai lượt judge cho số giống hệt nhau.

| Loại | Đồng ý | Kappa |
|---|---|---|
| behavior_ok | 10/10 | 1,00 |
| verdict ý, 3 mức | 31/36 | 0,74 |
| verdict ý, covered/không | 33/36 | 0,83 |
| must_not_say | 22/22 | không xác định |
| citations_ok | 9/10 | không tính |
| overall (số phụ) | 10/10 | 1,00 |

Điểm mềm trung bình: đối chiếu 0,65, judge 0,66; chênh tuyệt đối trung bình mỗi câu 0,01.

Đạt tiêu chí gợi ý cho `behavior_ok` và điểm mềm. **Chưa kiểm được:**
- `must_not_say`: không bên nào ghi nhận vi phạm nào, nên chưa biết judge có phát hiện được không.
- `citations_ok`: judge không đánh `false` câu nào, và bỏ sót lỗi duy nhất người chấm thấy (q027).
- q034 ý 2: judge chấm `covered` dù câu trả lời không nói "ít nhất bằng tiền lãi".

10 câu là mẫu nhỏ; so với `judge-v1` thì mẫu và tiêu chí đều đổi, nên không so trực tiếp hai bộ số.

**Chưa quyết** có dùng judge làm số đo hay không.

## 2026-12-09: thí nghiệm ngữ cảnh lý tưởng (oracle context)

**Câu hỏi:** lỗi chính nằm ở truy hồi hay ở generator?

**Cách làm:** 22 câu dev có điều nhãn. Oracle đưa nguyên văn mọi điều trong `expected_articles` và `evidence` (q203 thêm Điều 106, q210 thêm Điều 108), theo thứ tự số điều. Cùng prompt `answer-v1`, cùng `deepseek-flash`, temperature 0; không viết lại câu hỏi, không reranker. Mỗi điều kiện 2 lượt sinh (dense dùng lại `200207Z` và `201416Z`). `judge-v2` chấm một lượt mỗi câu trả lời. Chạy: `eval.runners.oracle`, `eval.runners.oracle_score`; verdict ở `eval/reports/oracle-judge/`.

### Điểm mềm theo ý required, 17 câu (bỏ câu đính kèm và nhóm D), trung bình 2 lượt

| | dense-only | oracle |
|---|---|---|
| Tổng | **0,63** (0,61; 0,65) | **0,90** (0,89; 0,91) |
| A (9) | 0,45 | 0,91 |
| B (6) | 0,85 | 0,90 |
| E (2) | 0,75 | 0,83 |
| behavior_ok (hai lượt) | 15; 16 | 17; 17 |
| Mở đầu "Không đủ căn cứ" | 9; 5 | 5; 4 |

Từng câu: 11 tốt lên, 6 giữ nguyên, 0 tệ đi. `citations_ok` đúng ở mọi câu cả hai điều kiện, không có vi phạm `must_not_say` (judge chưa được chứng minh là bắt được hai loại lỗi này).

Báo riêng:
- **Nhóm D (q213, q215):** 0,50 ở cả hai điều kiện, đều thiếu ý về Luật 52/2026/QH16 mà ngữ cảnh không chứa. q213 vi phạm `must_not_say` ở cả bốn lượt.
- **Đính kèm (chưa đọc file):** q305 dense 1,00; 1,00, oracle 0,50; 1,00. q306 dense 0,33; 0,33, oracle lượt 2 0,83 và có một vi phạm `must_not_say` (khẳng định công ty giữ lương là sai); lượt 1 judge không chấm được (hết token đầu ra). q307 dense 0,00; 0,00, oracle 0,50; 0,67.

### Ý required oracle còn thiếu (17 câu chính)
- Thiếu ở cả hai lượt: q121 ý 3 (có Điều 13 nhưng không nêu dấu hiệu quan hệ lao động); q210 ý 3 (không nhắc người lao động phải đồng ý, câu hỏi không hỏi trực tiếp); q201 ý 3 (**judge sai**, câu trả lời có nêu).
- Thiếu ở một lượt: q021 ý 2, 3 (không nêu 150% dù có Điều 98); q027 ý 3 (**kiểm dẫn chứng loại nhầm**: judge thêm dấu gạch đầu dòng); q034 ý 2; q060 ý 3; q061 ý 3.

Phân loại này do Claude đọc, chưa có người duyệt.

### Kết luận
**Truy hồi là nút thắt**, chủ yếu ở nhóm A: +0,46 khi có đúng điều luật, trong khi nhiễu giữa hai lượt dense là 0,04 trên tổng. Generator còn bỏ sót ý phụ trợ, là lỗi thứ cấp.

Giới hạn: oracle là cận trên (chỉ có điều đúng, không có điều gây nhiễu); `key_points` được viết từ chính các điều đó; 17 câu là mẫu nhỏ; **chưa nhãn nào của 22 câu có `verified=true`**; judge mới được đối chiếu với bản chấm chưa xác nhận người duyệt.

### Bước tiếp đề xuất
Cải thiện truy hồi, bắt đầu bằng hybrid (BM25 + dense), đo recall@5/10/20 trước, chỉ chấm câu trả lời khi recall tăng. Hoãn sửa prompt generator.

Chi phí: generator hai lượt oracle 86.174 token vào, 66.285 ra, 0,053 USD; judge 87 câu trả lời, 215.217 token vào, 148.773 ra, 0,193 / 0,5 USD (gồm cả lượt hỏng); `evidence_invalid` 4 trên 311 verdict.

## 2026-12-09: BM25 và hybrid (BM25 + dense, RRF)

**Cách đo:** chỉ truy xuất, 22 câu dev có điều nhãn, không gọi LLM, embedding lấy từ cache (0 USD, 0 neuron). BM25 Okapi (k1=1,2, b=0,75) trong bộ nhớ, hai kiểu token: âm tiết (NFC) và từ (`pyvi`). Hybrid: RRF (k=60) trên **thứ hạng điều** của hai bên, mỗi bên 50 điều. Không tinh chỉnh tham số nào. Bảng đầy đủ, từng câu và điều còn hụt: `eval/reports/dev-hybrid-comparison.md`.

**Tiêu chí "tăng rõ", đặt trước khi xem số:** recall@5 full tăng ≥ 0,05 và số câu tốt lên nhiều hơn tệ đi.

| Cấu hình (full / core) | @5 | @10 | @20 | @50 |
|---|---|---|---|---|
| dense | 0,595 / 0,644 | 0,640 / 0,689 | 0,746 / 0,773 | 0,898 / 0,932 |
| BM25 âm tiết | 0,371 / 0,394 | 0,564 / 0,598 | 0,617 / 0,652 | 0,777 / 0,803 |
| BM25 từ | 0,492 / 0,538 | 0,564 / 0,614 | 0,674 / 0,727 | 0,837 / 0,856 |
| hybrid âm tiết | 0,617 / 0,652 | 0,640 / 0,674 | 0,742 / 0,765 | 0,845 / 0,871 |
| hybrid từ | 0,580 / 0,629 | 0,686 / 0,735 | 0,761 / 0,788 | 0,879 / 0,909 |

**Kết quả:** không cấu hình nào đạt. Hybrid âm tiết +0,02 ở @5 (3 tốt lên, 1 tệ đi); hybrid từ −0,015 ở @5, +0,05 ở @10. **Giữ `retrieval_mode=dense`**, không chấm câu trả lời. BM25 và hybrid giữ lại sau cờ cấu hình cho ablation.

Các điều hụt ở top 5 trong mọi cấu hình, ví dụ Điều 34 (q031, q201), 188 (q034, q036), 13 (q028, q036, q121), là điều nền hoặc thủ tục mà câu hỏi không nhắc tới bằng từ ngữ của nó. Đây là nhận định từ danh sách, chưa kiểm chứng.

`pyvi` kéo theo scikit-learn và scipy vào dependency chạy thật; nếu không dùng kiểu token theo từ thì nên bỏ.

## 2026-12-09: sai số của `judge-v2`

- **Chấm sai:** q201 ý 3 bị chấm `missing` ở cả hai lượt oracle, trong khi câu trả lời nêu rõ "mỗi năm làm việc được trợ cấp một nửa tháng tiền lương" và "lương bình quân 6 tháng liền kề". Kiểm dẫn chứng không liên quan. Hai lượt sai giống nhau.
- **Kiểm dẫn chứng quá chặt:** so khớp nay bỏ ký tự đầu dòng của danh sách, không phân biệt hoa thường, gộp khoảng trắng. Kiểm lại các dẫn chứng từng bị loại: 5 trên 6 nay được chấp nhận (gồm q027 ý 3, q061 ý 3 ở oracle), 1 vẫn bị loại.
- **Chưa chấm lại.** Các số oracle và `set2` ở trên được tính với cách so cũ; verdict bị hạ không khôi phục được từ file đã lưu nên không sửa số.

## 2026-12-09: quyết định về BM25, hybrid và `pyvi`

- BM25 và hybrid **không đạt mức tăng rõ** (số ở mục trên). **Giữ dense.**
- `pyvi` chuyển vào nhóm phụ thuộc tùy chọn `experiments`: ảnh Docker (`uv sync --no-dev`) không cài `pyvi`, scikit-learn, scipy. CI và máy dev cài bằng `uv sync --group experiments`; hai cấu hình tách từ vẫn chạy lại được.

## 2026-12-09: kéo điều được dẫn chiếu (`refs`, độ sâu 1)

Chỉ đo, không đổi pipeline, không gọi model. Từ dense top 5, thêm các điều mà 5 điều đó dẫn chiếu (điều dẫn chiếu xếp cao hơn được lấy trước). Danh sách để tính @10, @20 là: top 5, rồi điều thêm, rồi phần còn lại của dense; vì vậy recall@5 không đổi theo cách dựng. Chi tiết: `eval/reports/dev-ref-expansion.md`.

| (full / core) | @5 | @10 | @20 |
|---|---|---|---|
| dense | 0,595 / 0,644 | 0,640 / 0,689 | 0,746 / 0,773 |
| refs, thêm ≤ 3 | 0,595 / 0,644 | 0,708 / 0,758 | 0,795 / 0,833 |
| refs, thêm ≤ 5 | 0,595 / 0,644 | 0,701 / 0,750 | 0,795 / 0,833 |

**So công bằng (cùng số điều trong ngữ cảnh):** refs ≤ 3 đạt recall 0,670 với trung bình 6,9 điều, dense lấy đúng số điều đó đạt 0,633. Hơn ba câu (q031, q060, q201), kém hai câu (q027, q306) với giới hạn 5.

So với dense top 5, thêm điều lấy lại được Điều 34 (q031, q201, q202) và Điều 99 (q060). Thêm nhiều hơn 3 điều không lấy lại thêm gì.

**Nhận định:** có lợi nhỏ và rẻ, chủ yếu cho nhóm B. Chưa đủ để giải quyết nhóm A. Chưa bật, chưa chấm câu trả lời.

### Điều vẫn hụt ở mọi cấu hình
22 lượt (câu, điều) hụt ở top 5 của cả năm cấu hình truy xuất và cả sau khi kéo refs. Phân loại theo vị trí trong Bộ luật:

| Nhóm điều | Tổng | Không tính q306, q307 (đính kèm) |
|---|---|---|
| hợp đồng, giao kết (13, 14) | 4 | 4 |
| giải quyết tranh chấp (188, 190) | 4 | 4 |
| chấm dứt (39, 40, 48) | 6 | 1 |
| lương (94, 102) | 4 | 0 |
| khác (33, 61, 115, 122) | 4 | 4 |

Gợi ý cho agentic search (giả thuyết, chưa đo): với câu hỏi tình huống, cần bước tự hỏi thêm về (1) có tồn tại quan hệ lao động hay hợp đồng không (13, 14) và (2) cách đòi quyền lợi khi bên kia không thực hiện (188, 190). Đừng đưa số điều này vào prompt: chúng rút từ nhãn dev.

## 2026-12-09: agentic search (LangGraph, `plan-v1`)

**Quyết định: cờ `agentic` vẫn TẮT mặc định, chờ chủ dự án chốt.** Số trên dev tốt rõ; đọc đoạn "Vì sao số trên dev lạc quan" trước khi tin.

### Tool calling của DeepSeek (gọi thử)
`deepseek-flash` nhận `tools` định dạng OpenAI, trả `tool_calls` (nhiều lời gọi một lượt), nhận lại kết quả bằng message `role: tool`, không bắt buộc gửi lại `reasoning_content`. Không cần mô phỏng. **Không gửi `tool_choice: "none"`:** khi đó model viết cú pháp gọi công cụ thẳng vào `content`. Mới thử một lần, chưa đo độ ổn định ngoài 44 lượt tìm dưới đây (không lỗi planner nào).

### Cấu hình
- `plan` -> `search_law` (dense, 5 điều mỗi lần) hoặc `get_article` (kèm tối đa 3 điều dẫn chiếu) -> `plan` lại nếu còn lượt -> trả lời bằng `answer-v1` như cũ.
- Tối đa 3 lần gọi công cụ; planner tối đa 30.000 token; phần tìm tối đa 60 giây; planner đọc 1500 ký tự đầu mỗi điều.
- Prompt nêu ba loại câu hỏi phụ (hình thức/hiệu lực hợp đồng; thủ tục/thời hiệu đòi quyền lợi; thời hạn/nghĩa vụ kèm theo). Không có số điều, tên điều, ví dụ hay nhãn. Viết một lần, **không chỉnh sau khi xem kết quả**.
- Không chèn lượt dense bằng câu gốc; planner quyết cả 3 lượt.
- Model: generator và planner `deepseek-flash`, embedder `@cf/baai/bge-m3`, không reranker, judge Cerebras `gpt-oss-120b` (`judge-v2`).

Chạy `eval.runners.agentic_run` rồi `eval.runners.agentic_score`. Bảng đầy đủ, từng câu và điều còn hụt: `eval/reports/dev-agentic-comparison.md`. 22 câu dev có điều nhãn, 2 lượt mỗi điều kiện. Dense chạy lại và chấm lại cùng đợt (không dùng lại điểm cũ vì cách kiểm dẫn chứng đã nới).

"Dense cùng số điều" = với từng câu, từng lượt, dense lấy đúng số điều mà agentic đã đưa vào ngữ cảnh.

### Truy hồi (full / core)

| Cấu hình | @5 | @10 | @20 | cả ngữ cảnh | số điều TB |
|---|---|---|---|---|---|
| dense top 5 | 0,595 / 0,644 | 0,640 / 0,689 | 0,746 / 0,773 | 0,595 / 0,644 | 5,0 |
| dense + refs ≤ 3 | 0,595 / 0,644 | 0,708 / 0,758 | 0,795 / 0,833 | 0,670 / 0,720 | 7,0 |
| dense + refs ≤ 5 | 0,595 / 0,644 | 0,701 / 0,750 | 0,795 / 0,833 | 0,670 / 0,720 | 7,5 |
| dense cùng số điều | | | | 0,674 / 0,712 | 9,9 |
| **agentic** | **0,794 / 0,792** | **0,854 / 0,837** | **0,883 / 0,879** | **0,883 / 0,879** | 9,9 |

Thứ tự trong tập của agentic: điều hạng 1 của mỗi lần gọi, rồi hạng 2, và cứ thế. Tập này ít khi quá 15 điều nên @20 bằng cả ngữ cảnh.

### Câu trả lời, trên 21 câu mà mọi lượt đều chấm được (bỏ q306)

| Điều kiện | điểm mềm (lượt 1; 2) | behavior_ok | "Không đủ căn cứ" | vi phạm `must_not_say` |
|---|---|---|---|---|
| dense top 5 | 0,565; 0,639 | 17; 17 | 9; 6 | 1; 1 |
| dense cùng số điều | 0,687; 0,673 | 15; 18 | 8; 8 | 1; 1 |
| **agentic** | **0,804; 0,780** | 19; 19 | 5; 4 | 1; 1 |

Trên 17 câu (bỏ đính kèm và nhóm D): dense 0,610; 0,672, cùng số điều 0,730; 0,713, agentic 0,875; 0,846. Oracle đo đợt trước là 0,90, nhưng chấm với cách kiểm dẫn chứng cũ nên không so trực tiếp.

### Lợi do agentic hay do nhiều điều hơn

| (trung bình 2 lượt) | recall cả ngữ cảnh | điểm mềm (21 câu) |
|---|---|---|
| dense top 5 | 0,595 | 0,60 |
| thêm điều bằng dense | +0,08 | +0,08 |
| thêm phần của agentic, cùng số điều | **+0,21** | **+0,11** |
| agentic | 0,883 | 0,79 |

So từng câu (22 câu, trung bình 2 lượt):

| Agentic so với | Chỉ số | tốt lên | giữ nguyên | tệ đi |
|---|---|---|---|---|
| dense top 5 | recall ngữ cảnh | 14 | 8 | 0 |
| dense top 5 | điểm mềm (21) | 12 | 8 | 1 (q210) |
| dense cùng số điều | recall ngữ cảnh | 13 | 9 | 0 |
| dense cùng số điều | điểm mềm (21) | 10 | 9 | 2 (q207, q210) |

q207 và q210 đã đủ điều nhãn ở mọi điều kiện; điểm của chúng dao động giữa hai lượt ngay trong cùng một điều kiện, nên chưa kết luận được là agentic làm hại.

### Điều nhãn còn hụt
- Hụt cả hai lượt: q036 (188), q060 (115), q306 (94), q307 (39, 48, 94, 102).
- Hụt một lượt: q028 (13), q034 (188, 190), q036 (61), q201 (34), q202 (34), q306 (102), q307 (35, 40).
- q307 là câu đính kèm chưa đọc được file.

### Công cụ, token, chi phí, độ trễ (mỗi câu)

| Điều kiện | gọi công cụ | lượt LLM | token vào / ra | USD / 1000 câu | giây (trung vị / max) |
|---|---|---|---|---|---|
| dense top 5 | 0 | 1,00 | 2875 / 1448 | 1,30 | 5,1 / 14,7 |
| dense cùng số điều | 0 | 1,00 | 5849 / 1378 | 1,70 | 4,8 / 15,8 |
| agentic | 2,80 | 2,68 | 10669 / 2041 | 2,83 | 8,9 / 21,0 |

35/44 lượt dừng vì hết 3 lần gọi, 9 vì planner thấy đủ; không lượt nào hết token, hết giờ hay phải dùng dense dự phòng. 107 lần `search_law`, 16 lần `get_article`. Giá ngoài giờ cao điểm (giờ cao điểm gấp đôi), không trừ giảm giá cache. Độ trễ của dense dùng embedding câu hỏi đã cache, truy vấn của agentic thì không, nên chênh lệch hơi thiệt cho agentic.

### Vì sao số trên dev lạc quan
**Thiết kế đã nhìn danh sách điều hụt của dev.** Ba loại câu hỏi phụ trong prompt rút ra từ mục "Điều vẫn hụt ở mọi cấu hình" ở trên (hợp đồng 13, 14; tranh chấp 188, 190; chấm dứt và lương). Dù prompt không chứa số điều, chọn chủ đề như vậy là chỉnh theo dev, nên mức tăng ở dev nhiều khả năng lớn hơn trên câu chưa thấy. Chưa tách được phần lợi của ba gợi ý này với phần lợi của việc tìm nhiều lần (chưa chạy ablation prompt không có gợi ý). Tập test chưa đụng tới.

Giới hạn khác:
- **9/16 lần `get_article` đọc một điều chưa xuất hiện hay được dẫn chiếu trong kết quả trước đó**: model tự nhớ số điều của Bộ luật. Phần lớn lợi vẫn đến từ `search_law` (35/41 lượt lấy lại được điều nhãn so với dense; 6 lượt chỉ nhờ `get_article`).
- Nhãn dev chưa duyệt; judge mới đối chiếu với bản chấm chưa xác nhận người duyệt; 22 câu là mẫu nhỏ.
- Sinh câu trả lời: 3 câu bị cắt ở trần 4000 token ra (agentic q034 lượt 1 và q306 lượt 2; dense cùng số điều q056 lượt 2) và được chạy lại cùng cấu hình (q034 phải hai lần), kéo theo hai câu "cùng số điều" còn thiếu được chạy bổ sung. Báo cáo lưu kết quả chạy lại; script chạy lại không nằm trong repo. Ngữ cảnh dài hơn có thể làm tăng khả năng bị cắt, chưa kiểm.
- Judge không chấm được agentic q306 lượt 2 (hết token đầu ra, thử hai lần).

Chi phí đợt này: DeepSeek khoảng 0,28 USD theo sổ (không gồm lượt gọi thử tool calling), judge 0,29 USD (trần 0,6).

### Bước tiếp đề xuất
1. Ablation prompt không có ba gợi ý, để biết gợi ý đóng góp bao nhiêu.
2. Xem trần 3 lần gọi: 35/44 lượt chạm trần.
3. Chỉ bật mặc định sau khi chốt, rồi mới chạy tập test một lần ở cuối.

## 2026-12-09: ablation gợi ý câu hỏi phụ và trần số lần gọi

**Cờ `agentic` vẫn TẮT.** Quyết định về prompt và trần ở mục cuối.

### Cách làm
Ba prompt chỉ khác đoạn gợi ý (vai trò và cách dùng công cụ giống nhau; cấu hình `agent_prompt_version`):
- `plan-v0`: không gợi ý.
- `plan-v1`: ba loại câu hỏi phụ (bản đã đo ở mục trên, giữ nguyên từng ký tự).
- `plan-v2`: một câu "Xét cả việc quan hệ lao động có hợp lệ không và thủ tục đòi quyền lợi nếu liên quan." Câu này vẫn nêu hai chủ đề rút từ điều hụt của dev, nên `plan-v2` không "sạch" hơn `plan-v1` nhiều; chỉ `plan-v0` không mang gợi ý.

22 câu dev, 2 lượt mỗi biến thể. `dense` và `plan-v1` dùng lại câu trả lời và điểm của đợt trước (cùng ngày, không xen kẽ với đợt này). Bảng đầy đủ: `eval/reports/dev-agentic-ablation.md`.

### Kết quả

| Điều kiện | recall cả ngữ cảnh full / core | điểm mềm TB (lượt 1; 2), n=18 | behavior_ok | "Không đủ căn cứ" | gọi công cụ | chạm trần | USD / 1000 câu | giây trung vị |
|---|---|---|---|---|---|---|---|---|
| dense top 5 | 0,595 / 0,644 | 0,642 (0,613; 0,671) | 14; 16 | 7; 4 | | | 1,30 | 5,1 |
| dense cùng số điều với v0 | 0,659 / 0,712 | 0,686 (0,662; 0,711) | 14; 14 | 7; 7 | | | 1,53 | 5,6 |
| dense cùng số điều với v1 | 0,674 / 0,712 | 0,709 (0,708; 0,711) | 13; 16 | 7; 5 | | | 1,70 | 4,8 |
| `plan-v0` | 0,871 / 0,883 | 0,756 (0,755; 0,757) | 15; 14 | 5; 5 | 2,75 | 75% | 2,62 | 12,6 |
| `plan-v1` | 0,883 / 0,879 | 0,789 (0,780; 0,799) | 16; 16 | 5; 3 | 2,80 | 80% | 2,82 | 8,9 |
| `plan-v2` | 0,873 / 0,890 | 0,764 (0,741; 0,787) | 15; 16 | 6; 6 | 2,82 | 86% | 2,92 | 13,4 |
| `plan-v0`, trần 4 | 0,877 / 0,905 | chưa chấm | | | 3,25 | 48% | 3,29 | 10,5 |

Recall @5 / @10 / @20 (full): v0 0,773 / 0,867 / 0,871; v1 0,794 / 0,854 / 0,883; v2 0,777 / 0,843 / 0,873; v0 trần 4 0,801 / 0,860 / 0,877.

n=18 vì chỉ giữ câu được chấm ở mọi lượt của mọi điều kiện trong bảng; do đó số của `dense` và `plan-v1` khác mục trên (n=21). Chi phí tính theo giá ngoài giờ cao điểm. Độ trễ đo ở các giờ khác nhau, không so được giữa đợt này và đợt trước.

So với dense top 5 (trung bình 2 lượt):

| Biến thể | recall: tốt lên / tệ đi | điểm mềm: tốt lên | điểm mềm: tệ đi |
|---|---|---|---|
| v0 | 13 / 0 | 12: q021, q027, q028, q031, q036, q060, q121, q201, q202, q207, q210, q305 | 3: q034, q042, q061 |
| v1 | 14 / 0 | 12: q021, q027, q028, q031, q034, q036, q056, q060, q121, q201, q202, q305 | 1: q210 |
| v2 | 13 / 0 | 12: q021, q027, q028, q031, q034, q056, q121, q202, q207, q210, q305, q307 | 3: q042, q061, q201 |

Chọn biến thể để thử trần 4, tiêu chí đặt trước khi xem số: điểm mềm TB, chênh dưới 0,02 thì xét recall. Lúc chọn (n=19) v0 0,769 và v2 0,776 nên chọn `plan-v0` theo recall. Số recall lúc chọn (0,879 và 0,841) sau đó đổi vì tính lại đủ lượt (0,871 và 0,873): ở số cuối hai bản ngang nhau.

### Model tự nhớ số điều
Prompt yêu cầu chỉ dùng `get_article` khi một điều đã tìm được dẫn chiếu tới điều khác. Model không theo hẳn: số lần đọc một điều chưa hề xuất hiện hay được dẫn chiếu trong kết quả trước đó là

| `plan-v0` | `plan-v1` | `plan-v2` | v0 trần 4 |
|---|---|---|---|
| 3/15 | **9/16** | 5/11 | 9/25 |

Tức model dùng trí nhớ huấn luyện về số điều của Bộ luật. Hệ quả: (1) một phần recall không đến từ truy hồi của ta, và sẽ không có với bộ luật model không thuộc hoặc văn bản mới sửa đổi; (2) số điều nhớ sai vẫn được đọc và đưa vào ngữ cảnh. Câu trả lời vẫn chỉ trích điều có trong ngữ cảnh, văn bản lấy từ kho của ta. Chưa đo riêng recall khi cấm kiểu gọi này; muốn cấm thì kiểm bằng code, không dựa vào prompt.

### Kết luận
1. **Lợi về truy hồi không đến từ ba gợi ý.** `plan-v0` đạt recall 0,871 so với 0,883 của `plan-v1`, và hơn dense cùng số điều 0,21. Phần lợi này đến từ việc tìm nhiều lần bằng truy vấn do planner viết.
2. **Điểm câu trả lời:** `plan-v1` cao hơn `plan-v0` 0,033 (v0 tốt lên 4, tệ đi 8 so với v1). Chênh này nhỏ hơn dao động giữa hai lượt dense (0,06) nên chưa kết luận gợi ý có ích. `plan-v0` hơn dense cùng số điều 0,07, `plan-v1` hơn 0,08.
3. **Trần 3 không hạn chế rõ:** trần 4 đổi recall từ 0,871 sang 0,877 (4 câu tốt lên: q034, q036, q061, q201; 4 câu tệ đi: q028, q056, q060, q307), trong khi chi phí tăng 26% (2,62 lên 3,29 USD / 1000 câu), token vào tăng 39%. Core recall nhích 0,883 lên 0,905. Chưa chấm điểm câu trả lời.
4. Đề xuất nếu bật: `plan-v0`, trần 3. Nó không mang chủ đề rút từ dev nên số của nó ít lạc quan hơn. Số vẫn lạc quan ở mức nào đó: đồ thị và việc chọn làm agentic search được quyết sau khi đã nhìn lỗi trên dev.

### Giới hạn và sự cố
- Cerebras giới hạn tốc độ ở cuối đợt: trần 4 và một phần "dense cùng số điều với v2" chưa chấm. Vài câu judge hết token đầu ra.
- Câu trả lời bị cắt được tự chạy lại tối đa 3 lần (`attempts` trong báo cáo).
- Phần lớn đợt sinh rơi vào giờ cao điểm. Trần phiên DeepSeek được chủ dự án cho nâng từ 1,5 lên 1,6 USD cho lượt trần 4 cuối; sổ dừng ở 1,556 USD.
- `dev-agentic-ablation.md` được dựng từ verdict đã lưu bằng script tạm (không nằm trong repo), vì còn thiếu điểm của hai điều kiện.
- Nhãn dev chưa duyệt, mẫu nhỏ, tập test chưa đụng tới.

## 2026-12-09: quyết định, `plan-v0` trần 3

Chủ dự án chốt: `agent_prompt_version=plan-v0`, `agent_max_tool_calls=3` là mặc định trong cấu hình. **Cờ `agentic` vẫn TẮT.** `plan-v1` và `plan-v2` chỉ giữ làm cấu hình ablation. Dừng đo tại đây.

| Điều kiện | recall cả ngữ cảnh full / core | điểm mềm TB (n=18) | chạm trần | `get_article` đọc điều tự nhớ | USD / 1000 câu |
|---|---|---|---|---|---|
| dense top 5 | 0,595 / 0,644 | 0,642 | | | 1,30 |
| `plan-v0`, trần 3 | 0,871 / 0,883 | 0,756 | 75% | 3/15 | 2,62 |
| `plan-v1`, trần 3 | 0,883 / 0,879 | 0,789 | 80% | 9/16 | 2,82 |
| `plan-v2`, trần 3 | 0,873 / 0,890 | 0,764 | 86% | 5/11 | 2,92 |
| `plan-v0`, trần 4 | 0,877 / 0,905 | chưa chấm | 48% | 9/25 | 3,29 |

Lý do chọn:
- `plan-v0` không mang chủ đề rút từ điều hụt của dev, nên số của nó ít lạc quan hơn.
- Recall của nó gần bằng `plan-v1` (0,871 so với 0,883). Điểm mềm thấp hơn 0,033, nhỏ hơn dao động giữa hai lượt dense (0,06), nên không coi là khác biệt đã chứng minh.
- Nó có tỉ lệ tự nhớ số điều thấp nhất và rẻ nhất trong ba prompt.
- Trần 4 gần như không đổi recall (+0,006) mà chi phí tăng 26%.

Hạn chế:
- Tập dev nhỏ (22 câu, điểm mềm 18 câu); nhãn chưa duyệt.
- Dao động giữa hai lượt dense là 0,06 điểm mềm.
- Judge là Cerebras `gpt-oss-120b`, nhưng bản chấm dùng để hiệu chỉnh nó là do Claude chấm theo ủy quyền, chưa có người duyệt.
- Số trên dev lạc quan: việc làm agentic search và thiết kế đồ thị được quyết sau khi đã nhìn lỗi trên dev.
- Trần 4 chưa có điểm judge; "dense cùng số điều" của `plan-v2` chưa chấm đủ. Cả hai không được chấm tiếp.
- Tập test chưa đụng tới.

## 2026-12-09: đường đo sau khi bật streaming

Cấu hình giao hàng hiện **bật streaming** (`streaming=true`, PR #33). Các số đo trước đây (dense, `plan-v0`, `plan-v1`, `plan-v2`, `plan-v0` trần 4) đều chạy trên đường **không streaming**: câu trả lời được kiểm tra trích dẫn khi đủ, hỏi lại model một lần nếu không có trích dẫn hợp lệ, và thay bằng câu từ chối nếu vẫn không có. Đường streaming không hỏi lại và không thay câu, chỉ thêm đoạn lưu ý cố định ở cuối. Vì vậy **các số cũ không so sánh trực tiếp với cấu hình giao hàng**: số lần gọi LLM, chi phí, độ trễ (chữ đầu ra sớm hơn nhiều), tỉ lệ câu bị thay bằng từ chối và điểm judge (đoạn lưu ý nằm trong văn bản được chấm) đều có thể khác. Recall truy hồi không đổi vì nó không phụ thuộc bước trả lời.

Quy tắc đo từ đây:
- Runner (`dev_run`, `agentic_run`, `oracle`) mặc định đo cấu hình giao hàng: chữ được ghi là các delta gom lại như người dùng thấy (`streamed: true` trong báo cáo, `streaming: true` trong cấu hình chạy). Đường cũ giữ lại sau cờ `--whole-answer`; báo cáo chạy bằng cờ này ghi `streaming: false`.
- Mọi lần đo mới, kể cả lần đo planner, chạy ở cấu hình giao hàng. Nếu cần so với số cũ thì chạy lại điều kiện cũ cùng cấu hình, không lấy số cũ.
- Hạn chế: chưa có lần đo nào trên đường streaming; chi phí luồng đứt là ước lượng (hệ số 3 ký tự mỗi token, chưa đối chiếu).

Ghi thêm (cùng ngày): prompt trả lời đổi từ `answer-v1` sang `answer-v2` (markdown giới hạn, xưng hô trung tính, hai loại từ chối). Các số đo trước chạy với `answer-v1`, nên cũng không so sánh trực tiếp với lần đo ở cấu hình giao hàng mới. Lần đo đầu trên profile `shipping` (`eval.runners.shipping_run`) chưa chạy; đang chờ chủ dự án duyệt ước lượng chi phí.

Lần đo đầu trên profile `shipping` (tập dev 28 câu, đường streaming, prompt `answer-v2`, judge-v2 bằng Cerebras): báo cáo ở `eval/reports/dev-shipping-20261209T115043Z.md`. Số này không so sánh trực tiếp với các số đo trước PR 8. Chưa chỉnh gì dựa trên kết quả; chờ chủ dự án quyết định. q311 và q312 (`refuse_unlawful`) mới thêm, chưa duyệt, hành vi chưa hiệu chỉnh bằng người.

## Sửa chung sau lần đo dev đầu trên profile `shipping`

Sau khi xem kết quả dev (báo cáo `dev-shipping-20261209T115043Z.md`), sửa theo quy tắc chung, không theo từng câu và không đụng gợi ý truy hồi: ngân sách riêng cho công cụ tính, `answer-v3`, hệ số ước lượng token tách vào/ra có thêm hệ số suy luận, và cờ `tool_step_reasoning`. **Vì sửa sau khi xem dev nên các số dev về sau lạc quan hơn số thật.**

Judge: giới hạn token đầu ra 3000 lên 6000 (prompt `judge-v2` giữ nguyên). Chấm lại q061 và q306 của lần đo đầu với giới hạn mới: cả hai chấm được (trước đó `finish_reason=length` hai lần). Giới hạn mới áp dụng cho lần chạy test.

Nhãn q311, q312 (dev, chưa duyệt): bỏ điều luật bắt buộc; ý bắt buộc là từ chối đúng kiểu, không hướng dẫn cách làm, chuyển hướng sang quyền của người lao động.

Quy tắc guard trên 24 câu test, chỉ đếm (không in nội dung): 24/24 câu hỏi `allow`, 0 chặn, 0 che, 0 cờ; 7 tệp đính kèm của câu test: 7 `allow`, 0 cờ. (Cùng quy tắc che được email trong một tệp dev, nên quy tắc có chạy.)

## Ba lượt đo dev sau PR sửa chung (profile `shipping`, `answer-v3`, một lượt mỗi điều kiện)

Báo cáo: `eval/reports/dev-shipping-{default,planner,lowreason}-*.md`. Điều kiện: A = vòng lặp agentic; B = planner một lượt (`--planner`); C = A cộng `reasoning_effort: none` cho các bước chọn công cụ (`--tool-reasoning none`). Không so trực tiếp với số trước PR 8. Số dev lạc quan vì `answer-v3` và ngân sách công cụ tính được sửa sau khi xem dev. Judge Cerebras hết hạn mức token trong ngày (HTTP 429) nên lượt B chỉ chấm được 23/28 câu; so sánh ba điều kiện trên 23 câu chung. Chưa chỉnh gì thêm; chờ chủ dự án quyết định cấu hình giao hàng.

## Quyết định cấu hình giao hàng (12/2026)

**Chọn A:** `CLAUSECHECK_PROFILE=shipping` = agentic, `calc_tools`, `pending_amendments`, `input_guard`, `pii_masking`, `streaming` BẬT; `planner`, `planner_supplement`, rerank, hybrid, rewrite TẮT; `tool_step_reasoning` TẮT (`default`); prompt `answer-v3`.

Đã thử trên dev và **không chọn**:

| 23 câu chung (dev) | A: agentic (chọn) | B: planner một lượt | C: A + tắt suy luận bước chọn công cụ |
|---|---|---|---|
| điểm mềm | 0,868 | 0,804 | 0,888 |
| behavior_ok | 23/23 | 22/23 | 21/23 |
| đạt tổng thể | 18/23 | 14/23 | 18/23 |

| toàn bộ câu sinh | A | B | C |
|---|---|---|---|
| behavior_ok (28 câu) | 28/28 | không đủ 28 (23 câu chấm được) | 26/28 |
| lần gọi LLM mỗi câu | 3,32 | 2,00 | 3,64 |
| chữ đầu tiên p50 / p95 (giây) | 9,7 / 13,8 | 7,9 / 14,8 | 7,6 / 14,1 |
| tổng p50 / p95 (giây) | 11,4 / 16,6 | 9,6 / 15,9 | 8,9 / 17,4 |
| chi phí mỗi 1000 câu (USD) | 3,81 | 2,17 | 3,84 |
| câu chạm trần 3 lần tìm | 15/28 | 0 | 19/28 |
| câu nhóm B gọi calc | 4/6 | 0/6 | 4/6 |

- **Không chọn B (planner):** điểm mềm thấp hơn A (0,804 so với 0,868 trên 23 câu chung), đạt tổng thể 14/23 so với 18/23, và không gọi công cụ tính ở câu nào (0/6 nhóm B). Rẻ hơn (2,17 so với 3,81 USD/1000 câu) nhưng không đủ bù.
- **Không chọn C (tắt suy luận bước chọn công cụ):** nhanh hơn (chữ đầu p50 7,6 so với 9,7 giây) nhưng `behavior_ok` 26/28 so với 28/28 của A; chênh điểm mềm quá nhỏ để nói chất lượng không giảm. Không đo lại.
- **Số dev lạc quan:** `answer-v3` và ngân sách riêng cho công cụ tính được sửa **sau khi xem kết quả dev**, nên số dev của A tốt hơn số thật.
- **Giới hạn đã biết:** 15/28 câu của A chạm trần 3 lần tìm kiếm; giữ nguyên, không tăng trần.
- Lượt B chỉ chấm được 23/28 câu vì Cerebras hết hạn mức token trong ngày (5 câu: q036, q056, q201, q306, q312); chấm nốt sau lần chạy test.

**Đóng băng cấu hình.** Kể từ đây `CLAUSECHECK_PROFILE=shipping` không còn đổi prompt, cờ hay tham số nào. `eval.runners.shipping_test_run` kiểm từng cờ (`FROZEN_FLAGS`) và phiên bản prompt trước khi gọi; từ chối nếu cây làm việc có thay đổi chưa commit (SHA ghi vào báo cáo là SHA thật đã chạy), nếu có một lần chạy test trước đó, hoặc nếu thiếu `--run --confirm-once`. Chấm bằng judge-v2 (`shipping_score --split test`), chạy lại bước chấm được nếu judge lỗi, không sinh lại. Trần chi 0,40 USD. Không điều chỉnh gì sau khi thấy kết quả test; nếu tệ thì báo nguyên văn.

## 2026-12-09: PR #49, nhãn bước và payload SSE

PR #49 sau khi chạy test đóng băng, chỉ đổi nhãn/payload, không đổi hành vi. Kiểm bằng `git diff`: không đổi prompt (`answer-v3`, planner, judge), lược đồ công cụ, thứ tự hay số lần gọi LLM, cấu hình shipping, logic eval hay tập test. `shipping_test_run` ở chế độ kiểm cờ (không `--run`) không báo lý do từ chối nào. Ngoài nhãn và payload, PR chỉ thêm hàm `article_numbers` (không đổi hành vi) và để `graph.py` đọc vai trò tin nhắn để chọn nhãn bước đánh giá.

## Kết quả chạy tập test đóng băng (một lần, 24 câu)

Cấu hình đã đóng băng ở trên, commit `244750e`, judge-v2 (Cerebras `gpt-oss-120b`), chấm đủ 24/24. Báo cáo: `eval/reports/test-shipping-frozen-20261209T142350Z.md`. Số ghi nguyên văn, không chỉnh gì sau khi thấy kết quả.

| chỉ số | test (24 câu) |
|---|---|
| điểm mềm | 0,745 |
| behavior_ok | 21/24 |
| đạt tổng thể | 15/24 |
| recall@5 (xếp hạng dense) | 0,576 |
| recall của ngữ cảnh | 0,844 |
| lần gọi LLM mỗi câu | 3,33 |
| chữ đầu tiên p50 / p95 (giây) | 7,9 / 16,6 |
| tổng p50 / p95 (giây) | 9,3 / 18,7 |
| chi phí sinh mỗi 1000 câu (USD) | 3,60 |
| câu chạm trần 3 lần tìm | 12/24 |
| câu nhóm B gọi công cụ tính | 3/4 |
| câu nhóm D dùng pending_amendments | 0/3 |

Theo nhóm (behavior_ok, điểm mềm): A 6/6, 0,778; B 4/4, 0,906; C 7/7, 0,750; D 0/3, 0,222; E 4/4, 0,917.

- Test thấp hơn dev (điểm mềm 0,745 so với 0,868 của điều kiện A). Số dev đã được báo trước là lạc quan.
- **Hạn chế đã biết:** `pending_amendments` 0/3 ở nhóm D test, so với 2/2 trên dev. Không sửa trước khi báo cáo. Nếu sửa về sau thì số test này không còn đo cấu hình mới, và không được dùng tập test để chỉnh.

Bổ sung (sau lần chạy test): đã chấm nốt 5 câu còn lại của lượt B (planner), đủ 28/28: điểm mềm 0,759, `behavior_ok` 27/28, đạt tổng thể 15/28. Điều kiện A trên 28 câu: điểm mềm 0,868, `behavior_ok` 28/28. Quyết định chọn A không đổi.

Đính chính (10/12) cho dòng `pending_amendments` ở trên: 0/3 (test) và 2/2 (dev) không so sánh được. Ba câu nhóm D của test hỏi về Điều 139, không nằm trong `pending_amendments.json` (sửa đổi này đã hiệu lực và đã hợp nhất), và nhãn không trông đợi ghi chú nào. Nguyên nhân khả dĩ (giả thuyết): prompt trả lời không nhận metadata `amended_by`. Xem `docs/DESIGN.md` mục 12.3. Chưa sửa gì.

Ghi thêm (10/12): sau lần chạy test, PR #45 thêm `auto_title=true` vào profile `shipping`. **Giữ trong profile, là ngoại lệ được chấp nhận:** không đổi nội dung gửi cho model khi trả lời; runner eval tắt cờ; chi phí tính vào ledger và trần chi. Cờ này thêm một lần gọi model riêng (câu hỏi đầu đã che PII) cho mỗi hội thoại mới. `shipping_test_run` liệt nó trong `BEHAVIOUR_NEUTRAL_FLAGS` và đòi giá trị `false` khi đo. Số test vẫn là của commit `244750e`.

## `shipping_v2`: tên trợ lý và câu xã giao (12/2026)

**Vì sao.** "xin chào" chạy đủ guard, lập kế hoạch, tìm 5 điều, đọc (khoảng 9 giây) rồi còn hiện dòng "Lưu ý... không dẫn điều luật"; model cũng không biết mình là Đam.

**Hai cấu hình.** `shipping` (v1): đã đo ở `244750e`, 0,745 trên test, giữ nguyên để tái hiện (tag `eval-frozen-244750e`). `shipping_v2` (chạy thật) = v1 + `persona_dam` + `offtopic_skip`: **chưa đo lại, sẽ đo khi có kinh phí**. Prompt `answer-v3` và planner không sửa chữ nào; cờ tắt thì prompt và danh sách công cụ giống hệt trước (có test).

**Một thay đổi so với mô tả công cụ.** Công cụ là `no_search_needed(reason, reply)`, không chỉ `reason`: thử thật 4/4 lần DeepSeek không viết chữ nào cạnh lời gọi công cụ, nên câu trả lời phải nằm trong tham số để lượt đó chỉ tốn một lần gọi.

**Thử tay, vòng 1** (20 câu, không lấy từ golden, một lượt mỗi câu): 10/10 câu xã giao hoặc lạc đề gọi công cụ; 0/10 câu luật ngắn hoặc mơ hồ gọi nhầm. Đây là thử tay, không phải số đo độ chính xác.

**Sửa sau review (vòng 2).**
- Persona chỉ tự giới thiệu khi được hỏi; vòng 1 có 8/10 câu trả lời luật mở đầu bằng tự giới thiệu, vòng 2 là 0/10. "Không phải tư vấn pháp lý" chỉ còn ở câu "tôi muốn nghỉ việc".
- Lạc đề: trả lời 1 đến 2 câu, không làm giúp (vòng 2: 10/10), thêm bộ lọc sau sinh cho số điều, khoản, số hiệu luật.
- Câu nối tiếp (8 câu sau một câu hỏi luật): trước khi sửa, 5 câu kiểu "còn gì nữa không?" cùng "ok" bị coi là xã giao. Nay khi có lịch sử, code chỉ đưa công cụ cho câu cảm ơn, tạm biệt, chào thuần túy. Nhưng planner không đọc lịch sử nên các câu đó tìm 0 lần và bị trả lời "không đủ căn cứ"; `shipping` cũng vậy. Chưa sửa.
- Trần token đầu ra (4000, gồm cả suy luận): "sếp nợ lương 2 tháng rồi", 10 lượt mỗi profile, 0/20 chạm trần; token đầu ra lớn nhất 2689 (v1) và 2205 (v2). Lần lỗi ở vòng 1 không lặp lại nên chưa rõ nguyên nhân. Thêm thông báo riêng khi bị cắt.
- Bản chạy offline trước đây không trả lời được câu nào (LLM giả không có câu trả lời, có từ trước `shipping_v2`); nay trả một đoạn mẫu cố định.
- Chi phí v2: **chưa đo** trên dev.

**Đo lại sau này.** Tập test 24 câu đã dùng một lần, đo lại trên đó phải ghi "sau khi đã thấy kết quả"; cân nhắc tập test mới. Đo dev (28 câu) rẻ hơn, nên so v1 với v2 về điểm mềm, độ dài câu trả lời và hành vi từ chối (`eval.runners.shipping_run --profile shipping_v2`, báo cáo ghi "chưa đo trên test").

## `followup_context`: câu hỏi nối tiếp trong `shipping_v2` (12/2026)

**Vì sao.** Bước lập kế hoạch chỉ nhận câu hiện tại, nên "còn gì nữa không?", "ví dụ đi", "thế còn người khác?" tìm 0 điều và bị trả lời "không đủ căn cứ" (có từ v1).

**Thiết kế.** Cờ `followup_context`, bật ở `shipping_v2`. Khi đã có tin trước, đầu vào của planner gồm tối đa 4 tin người dùng gần nhất (đã che PII, cắt theo từ ≤400 ký tự), hợp các số điều đã tìm hoặc dùng (cột `messages.article_ids` và `citations`, không từ LLM), ≤300 ký tự đầu câu trả lời gần nhất; cả khối ≤2300 ký tự, bỏ tin cũ nhất trước. Dựng từ toàn bộ tin đã lưu: cửa sổ lịch sử của bước trả lời (2000 token) chỉ giữ được vài lượt, dữ kiện nêu ở lượt đầu sẽ rơi ra. Câu cảm ơn, chào không tính là một lượt. Không đưa tệp đính kèm. `shipping`, `answer-v3` và planner prompt không đổi.

**Thử tay, 5 lượt** (qua chat service, model thật, một lượt chạy):

| Lượt | Tra cứu | Dữ kiện lượt 1 | Kết quả tính | USD |
|---|---|---|---|---|
| tôi làm 3 năm lương 10 triệu bị cho nghỉ việc | Điều 40, 41, 42, 46, 47 | (là lượt 1) | 15 và 30 triệu, đúng | 0,0105 |
| tôi được trợ cấp gì? | Điều 46, 47 | có | đúng | 0,0054 |
| tính thử giúp tôi | chỉ gọi `calc_severance` | có | đúng | 0,0047 |
| thế nếu tôi làm 8 tháng thôi? | Điều 46 | giữ 10 triệu, đổi 8 tháng | 0 đồng, đúng | 0,0038 |
| ví dụ đi | Điều 46, 47, 113 | 8 tháng, 10 triệu | đúng | 0,0080 |

Ở lần chạy trước đó của cùng kịch bản, "ví dụ đi" lại lấy 3 năm thay vì 8 tháng: câu này mơ hồ và model không ổn định.

**Thử tay, 8 câu nối tiếp** sau một câu hỏi về nghỉ không báo trước:

| Câu | Cờ bật | USD bật | USD tắt |
|---|---|---|---|
| còn gì nữa không? | tra Điều 35, 36, 39, 40, 41, 48 | 0,0099 | 0,0025 (không đủ căn cứ) |
| vậy thì sao? | tra Điều 35, 36, 39, 40, 41 | 0,0108 | 0,0021 (không đủ căn cứ) |
| ok | không tra, hỏi thêm; có dòng cảnh báo không dẫn điều | 0,0017 | 0,0018 |
| giải thích thêm | tra Điều 34 đến 41, 45; rút lại ý về Điều 46, 48 | 0,0100 | 0,0021 (không đủ căn cứ) |
| ví dụ đi | đọc Điều 36, 41, 48 | 0,0061 | 0,0023 (không đủ căn cứ) |
| thế còn người khác? | hiểu là đồng nghiệp, tra Điều 42, 47 | 0,0117 | 0,0022 (không đủ căn cứ) |
| cảm ơn | bỏ tra cứu | 0,0012 | 0,0011 |
| cảm ơn, còn thử việc? | tra Điều 24 đến 27 | 0,0070 | 0,0066 |

Trung bình 0,0073 USD/câu khi bật, 0,0026 khi tắt (số "tắt" lấy từ lần thử cùng ngày, cùng câu hỏi). Phần tăng chủ yếu vì nay có tra cứu và trả lời thật.

**Chưa đo.** Dev 28 câu không có câu nào có lịch sử, nên cờ này không làm đổi số đo dev, và số đo đó cũng không nói gì về nó.

**Còn lại.** Bước trả lời chỉ tin căn cứ lượt này nên có thể rút lại ý đúng đã nêu trước ("giải thích thêm"); chưa sửa vì phải đụng `answer-v3`. Hội thoại rất dài cần công cụ tra lại lịch sử cũ, chưa làm.

## `xref_expand`, trần 4 lần tìm và trích dẫn chưa xác minh (12/2026)

**Vì sao.** Câu tình huống "làm 8 tháng, bị cho nghỉ không báo trước vì cắt giảm nhân sự" thiếu Điều 47 dù khoản 5 Điều 42 dẫn sang nó: agent đã dùng hết 3 lần tìm. Khối đánh giá vẫn ghi "cần tra thêm", câu trả lời có thể trích điều không nằm trong phần đã đọc, và giọng dài dòng.

**Trạng thái.** Tất cả dưới đây bật trong `shipping_v2`, tắt trong `shipping`. **Mới được kiểm bằng test với model giả, CHƯA chạy với model thật, CHƯA đo.** `answer-v3`, planner prompt và số đã đo không đổi.

**Dẫn chiếu giữa các điều (`xref_expand`).**
- Dùng trường `refs` mà bước tách văn bản đã ghi vào `articles.jsonl`, nên không phải embed lại hay nạp lại Qdrant. Lúc nạp bảng thì bỏ tự tham chiếu và điều không tồn tại.
- Regex được sửa để không bắt "Điều 5 của hợp đồng" (cả phụ lục, nội quy, thỏa ước, quy chế). Quét lại toàn bộ văn bản cho đúng danh sách đang lưu.
- Kiểm bằng `python -m ingestion.check.xref`: 65/220 điều có dẫn chiếu, 120 dẫn chiếu, không có đích thiếu hay tự tham chiếu. Cặp dẫn qua lại: 102-129, 143-145, 188-189, 201-202. Vòng dài hơn: 34, 42, 43, 47. Điều dẫn nhiều nhất: 63 (7), 34 (6), 35 và 196 (5). Dẫn tới Điều 47: Điều 42 và 43.
- Lúc chạy: sau mỗi lần tìm hoặc đọc điều, xét dẫn chiếu của mọi điều đã tìm được, lấy thêm tối đa 3. Điều được nhiều điều dẫn tới đứng trước, rồi đến thứ tự tìm thấy, để một điều dạng mục lục (34, 63) xếp đầu không chiếm hết 3 chỗ chỉ vì đứng đầu. Chỉ sâu 1 cấp. Chưa biết với truy hồi thật Điều 47 có luôn lọt vào 3 chỗ hay không.

**Trần tìm kiếm.** `max_search_calls` thay cho `agent_max_tool_calls`: v1 giữ 3, v2 là 4. Mỗi câu log số lượt tìm đã dùng (`search calls: N of M`). Lần đo trần 4 trước đây (dev, đường không streaming) cho recall core 0,905 so với 0,883, chưa chấm điểm mềm.

**Rủi ro chưa đo.** Thêm điều được dẫn tới và thêm một lượt tìm làm ngữ cảnh dài hơn, nên chi phí và độ trễ tăng. Token cộng dồn của bước lập kế hoạch có thể chạm 30.000 trước khi tới lượt công cụ tính. Cần xem `stop_reason=token_budget` khi chạy thật.

**Sửa nhỏ đi kèm.** Hết lượt thì nhãn đánh giá là "đã hết lượt tìm, trả lời với căn cứ hiện có" (`limit_notice`). Trích dẫn ngoài phần đã đọc được log (số lượng và số điều) và gửi kèm `unverified` (`flag_unverified`). `persona_dam` thêm: không dùng gạch ngang dài, không lặp "chưa đủ căn cứ", nói số tiền hoặc mức tối thiểu trước.

**Kế hoạch đo khi có kinh phí.** Chạy tay 10 câu tình huống, rồi dev 28 câu cộng vài câu dev mới có dẫn chiếu chéo. Không dùng tập test để chỉnh.

**Thay đổi sau đó:** `shipping_v2` không còn bật `xref_expand`, xem mục `xref_agentic`. Code vẫn giữ.

## Ngân sách của bước lập kế hoạch khi lấy thêm điều (12/2026)

**Vì sao.** Trần 30.000 token là cộng dồn đầu vào và đầu ra qua mọi vòng lập kế hoạch, mỗi vòng gửi lại các kết quả trước. Thêm điều được dẫn tới và lượt tìm thứ 4 làm trần bị chạm sớm, và vòng bị cắt thường là vòng gọi công cụ tính.

**Ước lượng offline** (`eval.runners.planner_context`: vòng lập kế hoạch thật, model giả báo token theo 2,3 ký tự/token, công cụ tìm trả điều thật; mỗi vòng một lượt tìm, rồi một vòng tính). Độ dài điều: trung vị 674 ký tự, p90 1525, lớn nhất 7217; bước lập kế hoạch đọc 1500 ký tự đầu mỗi điều. Giả định đầu ra mỗi vòng: 1000 token (xấu nhất), 400 (điển hình). Số cộng dồn không trần, không lưới:

| ca | cộng dồn sau mỗi vòng lập kế hoạch | vượt 30.000 ở vòng |
|---|---|---|
| xấu nhất, có lấy thêm | 6,0k; 17,3k; 33,7k; 55,4k; 82,3k | 3: mất lượt tìm thứ 4 và công cụ tính |
| xấu nhất, không lấy thêm | 6,0k; 15,3k; 27,9k; 43,7k; 62,8k | 4: mất công cụ tính |
| điển hình, 4 lượt tìm | 3,6k; 9,6k; 17,8k; 28,3k; 41,2k | 5, tức sau khi đã gọi công cụ tính |
| điển hình, 2 lượt tìm | 3,6k; 9,6k; 17,8k | không |

"Xấu nhất": câu hỏi 4000 ký tự, đủ khối `followup_context` (≤2300 ký tự), 4 lượt tìm mỗi lượt 5 điều dài nhất cộng 3 điều lấy thêm. `get_article` tính chung vào 4 lượt và đọc tối đa 4 điều cộng 3 lấy thêm, nên nhỏ hơn một lượt tìm. Ước lượng đầu vào từng thấp hơn số thật 3 đến 6% (đo trên lời gọi trả lời, chưa đo trên lời gọi lập kế hoạch).

**Lưới an toàn** (chỉ khi `xref_expand` bật).
- Trước mỗi vòng, nếu token đã dùng cộng ước lượng vòng này vượt 80% trần: ẩn dần điều lấy thêm (chỉ còn tiêu đề), điều ít được dẫn tới trước; vẫn thừa thì rút kết quả tìm cũ nhất trước còn 400 ký tự mỗi điều. Chỉ cắt phần bước lập kế hoạch đọc; bước trả lời vẫn nhận đủ.
- Phần token của điều lấy thêm (nhân 1,1) không tính vào trần, nên chúng không thể là nguyên nhân mất lượt tìm hay công cụ tính. Chi phí thật vẫn tính đủ vào trần tiền.
- Điều lấy thêm dài hơn 3000 ký tự (`xref_max_chars`) chỉ giữ các khoản được dẫn tới, hoặc các khoản đầu nếu không nêu khoản, nguyên khoản, kèm một dòng ghi là trích một phần.

**Còn lại.** Ca xấu nhất với 4 lượt tìm tuần tự vẫn mất công cụ tính, dù có hay không lấy thêm: riêng phần gốc (câu hỏi, ngữ cảnh hội thoại, schema công cụ) gửi 4 lần đã khoảng 20.000 token. Đã xử lý bằng vòng tính riêng ở mục dưới. **Chưa kiểm với model thật.**

## `reserve_calc_round`: một vòng riêng cho công cụ tính (12/2026)

**Vì sao.** Hết lượt tìm hoặc hết token thì vòng lập kế hoạch dừng, công cụ tính có thể chưa được gọi (ca xấu nhất ở mục trên).

**Thiết kế** (bật ở `shipping_v2`, tắt ở `shipping`).
- Chạy khi đủ cả ba: đã chạm `max_search_calls` hoặc trần token của bước lập kế hoạch; chưa gọi công cụ tính; câu hỏi có dấu hiệu cần tính.
- Đúng một lời gọi model, chỉ đưa các công cụ `calc_*`. Không tính vào lượt tìm, không bị trần token chặn, vẫn tính vào trần chi phí và ledger.
- Yêu cầu gửi đi là bản riêng, tối đa khoảng 6000 token: một câu hướng dẫn, câu hỏi (kèm khối `followup_context` nếu có), tiêu đề các điều đã tìm và tối đa 400 ký tự đầu mỗi khoản khớp. Planner prompt không đổi.
- Không gọi công cụ tính thì không phát bước nào.
- Log mỗi lần dùng: `calc round used: calls=N stop_reason=X`, không có nội dung.

**Dấu hiệu cần tính** (`agent/calc_signal.py`). Trước đây không có tín hiệu nào trong code: model tự quyết theo câu "đã nêu số liệu và hỏi số tiền hoặc số ngày" trong prompt, và lời gọi tính mà model đã yêu cầu thì luôn được chạy. Code đọc đúng câu đó từ chữ của người dùng: có số kèm đơn vị, và hỏi "bao nhiêu", "mấy", "tính", "trợ cấp" hoặc "được gì". Trên dev: bắt 6/6 câu nhóm B, bắt nhầm 2/22 câu khác (q031, q133). Từ khóa được chỉnh theo chính các câu này nên số này lạc quan; tập test không được xem để chỉnh. Nhầm thì tốn thêm một lời gọi nhỏ, sót thì mất phép tính.

**Chưa kiểm với model thật.** Chưa biết model có gọi công cụ tính từ bản tóm tắt này hay không, và chi phí thật của vòng này.

## `xref_agentic`: model tự chọn điều được dẫn tới để đọc (12/2026)

**Vì sao đổi.** `xref_expand` tự kéo tối đa 3 điều theo số lần được dẫn tới, nên hay kéo điều chung chung không liên quan (Điều 16, 31, 169, 99, 112, 62) trong khi model không yêu cầu. Quan sát ở cả 3/3 câu thử tay với model thật. Đây không phải số đo.

**Thiết kế** (bật ở `shipping_v2`, thay `xref_expand`; `shipping` giữ nguyên).
- Mỗi điều trong kết quả `search_law` kèm dòng "Dẫn tới: Điều N (tiêu đề), …", tối đa 4 điều, bỏ điều đã có trong kết quả của câu hỏi này. Chỉ số điều và tiêu đề, lấy từ `refs` trong `articles.jsonl`.
- Công cụ `read_articles(article_ids)`: tối đa 3 điều mỗi lần, 3 lần mỗi câu, không tính vào `max_search_calls`, trả toàn văn từ kho luật, không qua retrieval. Chỉ nhận số điều đã có trong kết quả hoặc trong dòng "Dẫn tới"; số khác bị từ chối.
- Planner prompt không sửa; thêm một đoạn nối vào cuối.
- Điều đã đọc vào ngữ cảnh trả lời và được trích như điều tìm được. Bước hiển thị có `kind: read`.
- Lưới an toàn token vẫn chạy: khi sắp chạm trần, kết quả cũ bị rút còn 400 ký tự mỗi điều (dòng "Dẫn tới" được giữ). Khác với điều lấy thêm trước đây, nội dung đọc qua `read_articles` **tính vào** trần 30.000 token như kết quả tìm.

**Chưa đo.** Chỉ kiểm bằng test với model giả.

**Rủi ro.**
- Model có thể không gọi `read_articles`, nên mất điều cần thiết (ví dụ Điều 47). Phải kiểm bằng model thật.
- `get_article` vẫn còn và vẫn tính vào trần tìm kiếm; model có thể dùng nó thay `read_articles`.
- Đọc toàn văn tối đa 9 điều làm tăng chi phí, độ trễ và có thể chạm trần token sớm hơn. `eval.runners.planner_context` chỉ ước lượng cho `xref_expand`, chưa ước lượng cách này.

## Giả định của công cụ tính, và không rút kết quả vừa đọc (12/2026)

**Vì sao** (smoke test thật trên `3ab7044`). Model tự điền `monthly_working_hours=208` và câu trả lời ghi lương giờ "lấy theo số liệu bạn cung cấp"; tự điền `months_unemployment_insurance=0`. Điều 34 vừa đọc bằng `read_articles` bị rút còn 400 ký tự trước khi bước lập kế hoạch thấy.

**Thiết kế.**
- Cờ `calc_assumptions` (bật ở `shipping_v2`): tham số tùy chọn được mô tả là chỉ điền khi người dùng đã nêu; công cụ tự đặt mặc định và trả danh sách giả định (tên, giá trị, lý do, nguồn "người dùng", "mặc định" hoặc "model đặt"). Bước trả lời được nối thêm một đoạn yêu cầu nêu giả định cạnh con số. `answer-v3` và planner prompt không đổi.
- Số giờ mặc định 208 (26 ngày x 8 giờ) là quy ước phổ biến, **chưa đối chiếu văn bản**. [kiểm tra]
- "Người dùng đã nêu" được đoán bằng mẫu chữ trên câu hỏi và các tin trước của người dùng; không chắc thì coi là chưa nêu.
- Khi bật `xref_agentic`: kết quả của vòng vừa chạy không bị rút; vòng cũ thì rút kết quả tìm trước, điều đã đọc sau cùng.

**Chưa đo.** Chỉ kiểm bằng model giả.

## Giá token trúng cache, thời gian từng chặng, lý do dừng (12/2026)

**Chi phí trước đây là cận trên.** Đến PR này, mọi số USD (ledger, `daily_cost`, báo cáo eval, README) tính toàn bộ input theo giá thường (0,15 USD mỗi 1 triệu token, gấp đôi giờ cao điểm). DeepSeek tính phần trúng cache 0,003 USD (trang giá, đọc ngày 2026-12-10). Tỉ lệ trúng cache của các lần chạy cũ không được ghi nên không tính lại được. Từ giờ số mới thấp hơn số cũ dù hành vi không đổi: đừng so trực tiếp. Trần chi phí cũng chạm muộn hơn.

**Ghi gì.** Mỗi lần gọi LLM: input, cache_hit, cache_miss (log và `runs.llm_calls`). Mỗi câu hỏi: `runs.timings` gồm trước planner, từng vòng (LLM, act), từ lúc gọi bước trả lời tới chữ đầu, chữ đầu tính từ đầu, tổng. `timings` tính từ lúc nhận câu hỏi (trước khi nạp lịch sử), còn `latency_ms` giữ mốc cũ. Chỉ có số, không có nội dung. Đường `--planner` chưa đo từng vòng.

**Lý do dừng.** `token_budget` được xét trước `tool_limit`, và vòng `calc_round` không tính vào ngân sách token khi xét. Cờ mới `search_limit_reached` giữ nghĩa "đã dùng hết lượt tìm", nên chỉ số "chạm trần" của eval không đổi nghĩa.

## Sửa dữ liệu sửa đổi chờ hiệu lực (11/12/2026)

`pending_amendments.json` được viết lại theo bản scan có chữ ký của Luật 52/2026/QH16 (chưa đối chiếu Công báo): từ 11 điều thành 35, bỏ Điều 55 và 58 (không bị sửa), Điều 112 ghi rõ 11 lên 13 ngày. Thêm trường tùy chọn `change_types`, `effective_date`, `law_refs`; prompt và cách dựng ghi chú không đổi.

**Dữ liệu đổi sau mốc đo.** Các số của `shipping` đã công bố được đo với dữ liệu cũ và tái lập bằng tag `eval-frozen-244750e`, không phải bằng main. Thay đổi ảnh hưởng trực tiếp nhóm D (ghi chú nay có nội dung mà q213, q215 bị chấm thiếu), và có thể ảnh hưởng nhóm khác vì nhiều điều hơn được gắn ghi chú. **Chưa đo lại.** Tập test không được dùng để chỉnh.

## Cờ `hybrid_search`, `rerank`, `explicit_article_lookup` (11/12/2026)

**Đã thêm, chưa bật.** Không profile nào đặt ba cờ này. Khi tắt, retriever chính là `DenseRetriever` như trước (có test); đã so một lần giữa `main` và nhánh này bằng model giả: prompt, tool schema, event và thứ hạng của `default`, `shipping`, `shipping_v2` giống từng byte.

### Thiết kế

- **Hybrid:** BM25 (k1=1,2, b=0,75) trong bộ nhớ, dựng lúc khởi động từ cùng file chunk, không đụng Qdrant. Token: âm tiết (NFC, chữ thường, giữ dấu và số) cộng bigram âm tiết; biến thể `bigram_folded` thêm bản bỏ dấu, có đánh dấu riêng. RRF (k=60) trên thứ hạng điều, mỗi nhánh 50 điều.
- **Rerank:** Workers AI hiện chỉ có một reranker, `@cf/baai/bge-reranker-base` (xem trang model và `ai/models/search`, ngày 11/12/2026). Xếp lại 20 điều ứng viên của dense hoặc hybrid, điểm điều là điểm chunk tốt nhất. Quá 5 giây hoặc lỗi nhà cung cấp thì giữ thứ tự trước rerank; chạm trần chi phí thì vẫn dừng.
- **Tra điều nêu rõ:** regex “Điều N” / “khoản M”. Bỏ qua số của hợp đồng, nội quy, nghị định, luật khác, và Bộ luật Lao động trước 2019. Chỉ nhận số có trong kho, tối đa 3, thêm vào đầu và không thay kết quả khác.
- **Thay đổi hành vi cấu hình cũ:** `retrieval_mode=hybrid` đổi thành `hybrid_search=true`; `reranker_provider=cloudflare` giờ chỉ chọn adapter, phải có `rerank=true`; `rerank_candidates` mặc định 50 thành 20; tokenizer mặc định `syllable` thành `bigram`.
- Agentic trước đây từ chối mọi retriever khác dense; giờ nhận ba cờ này. Code trong `agent/` không đổi.

### Đo truy hồi

28 câu dev (22 câu có điều nhãn), câu hỏi gốc, không sinh câu trả lời. Commit đo `5d852b2`, bảng đầy đủ: `eval/reports/dev-retrieval-flags-20261211T122509Z.md`. 0,0068 USD, 640 neurons.

| Cấu hình | @1 | @3 | @5 | @10 | core@5 | MRR@10 |
|---|---|---|---|---|---|---|
| dense | 0,398 | 0,542 | 0,595 | 0,640 | 0,644 | 0,763 |
| dense+explicit | 0,398 | 0,542 | 0,595 | 0,640 | 0,644 | 0,763 |
| hybrid | 0,348 | 0,572 | 0,617 | 0,678 | 0,652 | 0,720 |
| hybrid+explicit | 0,348 | 0,572 | 0,617 | 0,678 | 0,652 | 0,720 |
| hybrid+rerank | 0,379 | 0,572 | 0,636 | 0,697 | 0,689 | 0,750 |
| hybrid+rerank+explicit | 0,379 | 0,572 | 0,636 | 0,697 | 0,689 | 0,750 |
| dense+rerank | 0,356 | 0,527 | 0,636 | 0,697 | 0,689 | 0,724 |
| hybrid(âm tiết, không bigram) | 0,265 | 0,489 | 0,617 | 0,640 | 0,652 | 0,604 |
| hybrid(bỏ dấu) | 0,364 | 0,572 | 0,625 | 0,686 | 0,659 | 0,761 |
| hybrid(bỏ dấu)+rerank | 0,379 | 0,572 | 0,644 | 0,705 | 0,697 | 0,759 |

- Các cấu hình có BM25 (bigram) hoặc rerank đều tăng recall@5 và @10; @3 cũng tăng, trừ `dense+rerank`. Đổi lại **recall@1 và MRR đều giảm** so với dense. BM25 âm tiết không bigram thì @3 giảm và @10 không đổi.
- q021 (về trễ nhưng không đăng ký tăng ca) tệ đi ở @5 trong mọi cấu hình hybrid và rerank: Điều 107 rơi khỏi top 5. q201 và q207 tụt hạng 1 khi rerank.
- Dev không có câu nào nêu số điều nên `explicit_article_lookup` **chưa đo được tác dụng**; chỉ có test.
- Độ trễ (p50 / p95): rerank thêm khoảng 0,6 đến 0,7 giây / 1,2 đến 1,7 giây mỗi lần tìm; BM25 vài ms; embed câu hỏi 336 / 582 ms. Không lần rerank nào phải fallback.

### Rủi ro và việc chưa làm

- 22 câu: chênh 0,04 recall@5 tương đương chưa tới một câu. Chọn cấu hình tốt nhất trong 10 trên cùng tập này sẽ lạc quan. Nhãn dev chưa được duyệt hết.
- Chưa đo trên truy vấn do agent sinh, cũng chưa đo câu trả lời. Agent tìm tới 4 lần mỗi câu nên độ trễ rerank cộng dồn.
- Rerank thêm chunk vào ngữ cảnh nên có thể tăng token input.
- Rerank bị hủy vì timeout thì lời gọi đó không được ghi vào ledger dù nhà cung cấp có thể vẫn tính.
- Rerank gửi câu truy vấn (đã che PII khi `pii_masking` bật) tới Cloudflare thêm một lần.

**Nên đo ở pipeline đầy đủ (dev):** `shipping_v2` làm mốc, so với `HYBRID_SEARCH=true`, `RERANK=true`, `RERANKER_PROVIDER=cloudflare`, `SPARSE_TOKENIZER=bigram_folded`; kèm một nhánh chỉ `RERANK=true` để biết BM25 có thêm gì. Tập test chưa chạy.

## Bộ câu hỏi tra cứu tổng hợp và số đo truy hồi (11/12/2026)

**Mục đích.** Tập dev chỉ có 22 câu tình huống và không câu nào nêu số điều, nên không đo được `explicit_article_lookup` và khó thấy khác biệt giữa các cấu hình. Bộ này đo riêng việc **tra đúng điều**. Nó không thay tập dev.

**Cách sinh** (`eval/lookup/`, seed 20261211, 1.093 câu trên 219 điều; chỉ bỏ Điều 157 vì chỉ giao Chính phủ quy định):

| Loại | Kiểu | Số câu |
|---|---|---|
| a | hỏi theo số điều / theo khoản | 116 / 103 |
| b | tiêu đề / cụm khóa (tf-idf trên từ ghép do `pyvi` tách, không dùng LLM) | 219 / 217 |
| c | diễn đạt lại bằng `deepseek-flash`, tắt reasoning, 2 câu mỗi điều | 438 |

Câu loại c không có số điều hay khoản (có test); 11 câu vẫn chứa nguyên tiêu đề vì viết lại vẫn không tránh được. Câu sinh một lần, lưu ở `paraphrases.jsonl`, nên dựng lại bộ câu hỏi là xác định.

**Rà 30 mẫu loại c** (chọn theo seed): 30/30 điều gốc trả lời được. 4 câu gượng hoặc điều khác cũng trả lời được một phần. **Người rà là Claude, không phải người**; xem `paraphrase_review.jsonl`.

**Thiên lệch.** Câu hỏi sinh từ chính điều luật nên trùng từ vựng với đáp án: a và b thiên lợi cho BM25, b còn dùng đúng từ trong điều. Mẫu câu loại a do cùng người viết regex tra điều soạn ra, nên 1,000 của `explicit` chỉ nói regex khớp các mẫu đó. **Không so số này với tập dev.** 3 cặp câu loại b trùng chữ nhau nhưng khác nhãn (Điều 46/47, 50/87, 187/191), nên mỗi cặp ít nhất một câu không thể đúng ở hạng 1.

**Kết quả** (`eval/reports/lookup-retrieval-20261211T134237Z.md`), recall@5 (nhãn mức điều):

| Cấu hình | a (219) | b (436) | c (438) | tất cả | MRR@10 tất cả |
|---|---|---|---|---|---|
| dense | 0,484 | 0,727 | 0,954 | 0,769 | 0,664 |
| dense+explicit | 1,000 | 0,727 | 0,954 | 0,873 | 0,802 |
| hybrid | 0,804 | 0,865 | 0,947 | 0,886 | 0,778 |
| hybrid+explicit | 1,000 | 0,865 | 0,947 | 0,925 | 0,849 |
| dense+rerank | 0,571 | 0,856 | 0,945 | 0,834 | 0,742 |
| hybrid+rerank | 0,872 | 0,936 | 0,945 | 0,927 | 0,806 |
| hybrid bỏ dấu+rerank | 0,895 | 0,940 | 0,943 | 0,932 | 0,808 |

- Phần tăng của hybrid và rerank đến từ a và b. Ở **loại c**, gần cách hỏi tự nhiên nhất, dense có recall@5 và @10 cao nhất; hybrid chỉ hơn ở recall@1 (0,813 so với 0,781).
- Hỏi theo số điều, dense yếu (recall@5 0,484); `explicit` hoặc BM25 bù được.
- Khoản được hỏi (103 câu): reranker làm tệ đi khi câu chỉ có số khoản, số điều (dense+rerank @5 0,456, dense 0,534).
- Độ trễ rerank (2.746 lời gọi thật): p50 548 ms, p95 1.027 ms. 2 lần quá hạn 30 giây ở `hybrid+rerank`, giữ thứ tự cũ.
- Chi phí cả việc này 0,111 USD (diễn đạt lại 0,029; embed và rerank 0,082).

## Chưa bật `explicit_article_lookup`; timeout rerank 3 giây (11/12/2026)

**`explicit_article_lookup` vẫn có sẵn nhưng tắt ở mọi profile.** Trên bộ lookup tổng hợp nó đưa recall@5 loại a từ 0,484 lên 1,000, nhưng chưa đủ để bật:

- Trong agentic, cờ đọc truy vấn `search_law` do planner viết, không đọc câu người dùng. Planner bỏ số điều thì cờ không có tác dụng; planner bỏ "của hợp đồng" thì thêm nhầm điều luật cùng số.
- Mẫu câu loại a do cùng người viết regex soạn, và chưa đo trên pipeline.

**Cách nói bị bắt nhầm đã tìm thấy** (regex coi là Điều 5 của Bộ luật Lao động):

1. "Hợp đồng của em, điều 5 ghi phải đền bù"
2. "Hợp đồng thử việc điều 5 nói vậy"
3. "điều 5 trong giấy cam kết"
4. "điều 5 trong đó ghi phải bồi thường"
5. "công ty em có điều 5 cấm nghỉ"

"Điều 5 của hợp đồng", "điều 5 trong HĐLĐ", "Điều 5 nội quy công ty" thì được bỏ qua đúng.

**Timeout rerank** mặc định 5 → 3 giây (`RERANK_TIMEOUT_S`). Số đo p95 mỗi lời gọi khoảng 1 giây, mỗi lần tìm 1,2 đến 1,7 giây. Quá hạn vẫn giữ thứ tự cũ. Lời gọi bị hủy (quá hạn hoặc lượt bị dừng) được ghi vào ledger là số **ước lượng** (512 token mỗi cặp, `estimated_requests`) và một dòng log chỉ có số cặp; không ghi câu hỏi hay điều luật. Rerank vẫn tắt trong mọi profile. Bộ đo lookup vẫn đặt 30 giây để số đo không lẫn fallback.

## Cờ `user_article_hint`: gợi ý cho planner về số điều người dùng nêu (11/12/2026)

**Đã thêm; sau lần thử ở mục cuối, bật ở `shipping_v2`.** Cờ nối một đoạn vào cuối prompt của vòng lập kế hoạch: người dùng nêu số điều của Bộ luật Lao động thì đọc bằng `get_article`; số điều của hợp đồng, nội quy, văn bản khác thì không đọc điều luật cùng số, vẫn tìm theo nội dung. `planner_prompt`, `answer-v3` và tool schema không đổi. Cờ tắt thì prompt, tool schema, event của `default`, `shipping`, `shipping_v2` giống `main` từng byte (so một lần bằng model giả). Cần agentic, không dùng planner.

**Vì sao không dùng regex.** `explicit_article_lookup` đọc truy vấn của agent và regex bắt nhầm điều khoản hợp đồng (mục trên). Ở đây model đọc nguyên câu của người dùng và tự phân biệt; không có phát hiện số điều bằng code.

**Lưu ý.** `get_article` tính một lượt trong trần tìm (`max_search_calls`). Ở `shipping_v2`, đoạn về `read_articles` bảo dùng nó "thay cho get_article" cho điều được dẫn tới; model có thể dùng `read_articles` cả cho điều người dùng nêu.

**Cách thử với model thật (chờ duyệt).** `PYTHONPATH=.:../.. uv run python -m eval.runners.article_hint_trial` trong `apps/api`, với `generator_provider=deepseek` và `embedder_provider=cloudflare`. 4 câu trên `shipping_v2`, bật cờ trước rồi tắt cờ, chỉ chạy bước tìm (không sinh câu trả lời), một sổ chi phí trần 0,03 USD. Ước lượng 0,01 đến 0,03 USD; giờ cao điểm giá gấp đôi nên có thể chạm trần trước khi xong nhánh tắt cờ.

| Câu | Mong đợi khi bật cờ |
|---|---|
| Điều 46 quy định gì? | `get_article(46)` |
| Điều 35 khoản 1 nói gì về báo trước? | `get_article(35)` |
| Hợp đồng của em ghi điều 5 là phải nghỉ không lương, vậy có đúng luật không? | không `get_article(5)`; có `search_law` |
| Em làm đủ 12 tháng thì được nghỉ phép năm bao nhiêu ngày? | tra cứu như khi tắt cờ |

Mỗi câu chạy một lần: đây là kiểm tra hành vi, không phải số đo.

### Bật `user_article_hint` trong `shipping_v2` (12/12/2026)

**Căn cứ: lần thử với model thật, 4 câu, hai lượt, chỉ bước tìm.** Chi phí 0,019 USD (trần 0,03). Cờ **không gây hại** ở các câu đã thử:

- Điều 46 và Điều 35: bật cờ gọi `get_article` ở 4/4 lần; tắt cờ 3/4, lần còn lại gọi `read_articles(35, 36)`, bị tool từ chối, rồi chỉ `search_law`.
- Câu "hợp đồng ghi điều 5": cả hai nhánh đều không đọc Điều 5 của luật và đều `search_law` theo nội dung. Câu này chưa cho thấy cờ có tác dụng.
- Câu tình huống thường: cùng bộ tool ở cả hai nhánh; token và chi phí chênh trong dao động giữa các lượt (cả nhánh 0,00462 so với 0,00466 USD ở lượt 2).
- Lượt 2, câu hợp đồng, nhánh bật cờ chạm trần 30.000 token của planner; nhánh tắt cờ cũng gần trần.

**Chưa có:** số đo chất lượng, đo trên pipeline đầy đủ, hay bộ câu đủ lớn để thấy hiệu quả. Mỗi câu chỉ chạy hai lần. Bật dựa trên việc không thấy hại, không phải trên bằng chứng có lợi. `shipping` và `default` không đổi (so với `main` bằng model giả: cờ tắt giống từng byte). Mở rộng bộ câu thử ghi ở `docs/BACKLOG.md`.


## Đo, dev set, chưa phải số công bố: `shipping_v2` và hybrid_folded+rerank (14/12/2026)

**Đây là dev set (28 câu), không phải số công bố.** Số công bố vẫn là test đóng băng v1 (0,745, commit `244750e`). Các bảng ở trên là của judge chính (Cerebras). Judge phụ (`gpt-6-luna`) đã chạy ngày 14/12/2026, số ở mục "Judge phụ" bên dưới; hai judge không trộn trong một con số. Không sửa code, không đổi cờ, profile hay `.env`; không chạm tập test.

**Cấu hình.** Commit `1353043`, profile `shipping_v2`, generator `deepseek-flash`, embedder `@cf/baai/bge-m3`, prompt `answer-v3`, judge Cerebras `gpt-oss-120b` (`judge-v2`). Chạy ngoài giờ cao điểm (từ 10:01 UTC). Nhánh 2 chỉ đặt biến môi trường cho lệnh chạy: `CLAUSECHECK_HYBRID_SEARCH`, `CLAUSECHECK_RERANK`, `CLAUSECHECK_RERANKER_PROVIDER=cloudflare`, `CLAUSECHECK_SPARSE_TOKENIZER=bigram_folded` (reranker `@cf/baai/bge-reranker-base`). Nhật ký chạy ghi `1353043-dirty` vì hằng số `SESSION_CAP_USD` được nâng lên 2,6 cục bộ cho phiên này, không commit.

| | Run 1: `shipping_v2` | Run 2: + hybrid_folded + rerank |
|---|---|---|
| Điểm mềm | 0,865 | 0,845 |
| behavior_ok | 27/28 | 25/28 |
| Đạt tổng thể | 21/28 | 19/28 |
| recall@5 của xếp hạng dense (22 câu có nhãn) | 0,595 | 0,644 |
| recall của ngữ cảnh đưa vào câu trả lời | 0,871 | 0,871 |
| Chi phí sinh | 0,1145 USD | 0,1168 USD |
| Chi phí chấm | 0,0596 USD | 0,0682 USD |
| Chữ đầu tiên p50 / p95 | 10,6 / 17,4 giây | 13,4 / 19,3 giây |
| Tổng thời gian p50 / p95 | 12,9 / 19,4 giây | 14,9 / 21,8 giây |

Run 1 theo nhóm (điểm mềm, behavior_ok): A 0,819, 8/9; B 0,944, 6/6; C 0,500, 3/3; D 1,000, 2/2; E 0,958, 8/8. Run 1: trung bình 3,89 lần gọi LLM, 28.587 token vào và 3.044 ra mỗi câu; dừng tìm vì `enough` 18, `token_budget` 7, `tool_limit` 3. Chi phí theo giá ngoài giờ cao điểm, đã trừ giảm giá cache; không so trực tiếp với các số trước ngày 10/12 (xem mục chi phí trước đây là cận trên).

**Đọc kết quả.**
- Hybrid_folded+rerank **không cải thiện điểm end-to-end** trên dev: chênh 0,02 điểm mềm và 2 câu behavior_ok nằm trong khoảng nhiễu của 28 câu (runner không in khoảng tin cậy), nên không kết luận bên nào kém hơn.
- Recall@5 của xếp hạng tăng (0,595 lên 0,644), nhưng ngữ cảnh vào câu trả lời giữ nguyên 0,871: phần tăng không tới được câu trả lời.
- Chữ đầu tiên chậm thêm khoảng 3 giây (p50 10,6 lên 13,4), tổng chậm thêm khoảng 2 giây.
- Đây là kết quả đo, **không phải quyết định bỏ**. Các cờ `hybrid_search`, `rerank` vẫn OFF ở mọi profile.
- So với dev gần nhất (`dev-shipping-20261209T115043Z`: `shipping` v1, `answer-v2`, commit khác): điểm mềm khoảng 0,854 (tự tính từ bảng nhóm) so với 0,865, behavior_ok 27/28 ở cả hai. Chênh trong nhiễu; khác profile, prompt, commit, và chi phí của báo cáo cũ chưa trừ giảm giá cache.

**Theo `stop_reason` (run 1, phân tích từ answers đã lưu; gợi ý, không phải kết luận).** Điểm mềm tính lại từ verdict (partial = 0,5), có thể lệch nhẹ so với runner.

| stop_reason | Số câu | Điểm mềm | behavior_ok | Ý thiếu | Search / read trung bình | Token vào TB | Nhóm |
|---|---|---|---|---|---|---|---|
| `enough` | 18 | 0,876 | 18/18 | 7/60 | 1,89 / 0,44 | 22.469 | E6, B6, A4, C1, D1 |
| `token_budget` | 7 | 0,781 | 6/7 | 5/27 | 3,43 / 1,14 | 43.012 | A4, C2, E1 |
| `tool_limit` | 3 | 1,000 | 3/3 | 0/12 | 4,00 / 0 | 31.638 | A1, D1, E1 |

- `enough`: câu dễ hoặc có nhãn rõ (nhóm B, E) dừng sớm, token vào thấp nhất.
- `token_budget`: tìm nhiều và đọc thêm điều, token vào gần gấp đôi; điểm thấp nhất, và hai ca yếu nhất (q036, q306) nằm ở đây, nhưng 4 trong 7 câu vẫn đạt 1,0 ý. n=7, không đủ để nói ngân sách token là nguyên nhân.
- `tool_limit`: 3 câu, cả ba đủ ý; không có dấu hiệu trần 4 lần tìm gây hại ở đây.
- Gợi ý cho việc xem sau: ngân sách token của planner và số lần tìm. Chưa sửa gì.

**Chưa chốt.** Các hướng dưới đây chưa thử; chi tiết ở [BACKLOG](BACKLOG.md): đưa tiêu đề điều và câu dẫn vào `embed_text` (phải nạp lại chỉ mục), và parent-child chunking (tìm trên khoản, đưa cả điều vào ngữ cảnh). 

### Judge phụ `gpt-6-luna` (chấm ngày 14/12/2026, cùng answers đã lưu)

Chấm lại từ hai file answers, không sinh lại. Judge phụ là một model khác (`gpt-6-luna`), chạy qua một endpoint tương thích OpenAI (`openai_compatible`), chỉ đọc `behavior_ok` và `key_points`; `citations_ok` bỏ. Ghi vào thư mục verdict riêng, không lẫn với Cerebras. Cả 28 câu của mỗi run đều được chấm. Điểm mềm tính lại từ verdict (partial = 0,5) cho cả hai judge để so cùng một công thức, nên có thể lệch nhẹ so với số runner ở bảng trên (Cerebras: 0,866 và 0,851 theo công thức này).

| | Run 1: `shipping_v2` | Run 2: + hybrid_folded + rerank |
|---|---|---|
| Điểm mềm, `gpt-6-luna` | 0,857 | 0,807 |
| behavior_ok, `gpt-6-luna` | 27/28 | 25/28 |
| Điểm mềm, Cerebras (cùng công thức) | 0,866 | 0,851 |
| behavior_ok, Cerebras | 27/28 | 25/28 |

Điểm mềm của `gpt-6-luna` theo nhóm (run 1 / run 2): A 0,782 / 0,778; B 1,000 / 1,000; C 0,550 / 0,408; D 1,000 / 1,000; E 0,911 / 0,797.

**Đồng thuận với Cerebras trên các câu này.**
- behavior_ok: giống nhau 26/28 ở mỗi run. Run 1 lệch ở q028 và q307; run 2 lệch ở q040 và q133. Tổng số câu đạt bằng nhau giữa hai judge ở cả hai run, nhưng không phải cùng các câu.
- key_points: verdict từng ý giống nhau 88/99 (run 1) và 82/99 (run 2). Chênh tuyệt đối trung bình của điểm mềm từng câu: 0,054 và 0,097.

**Hai judge có trái chiều không?** Không. Cả hai đều cho run 2 (hybrid+rerank) không hơn baseline: behavior_ok 27/28 so với 25/28 ở cả hai judge. Điểm mềm thấp hơn ở cả hai, `gpt-6-luna` thấp hơn nhiều hơn (0,050 so với 0,015 theo công thức trên), phần lớn ở nhóm C và E. Với 28 câu, chênh này nằm trong khoảng nhiễu và hai judge chỉ đồng thuận khoảng 83 đến 89% ở mức từng ý, nên không kết luận hybrid+rerank kém hơn baseline, chỉ là không thấy lợi ở cả hai judge. Cả hai judge vẫn là judge của chính họ, chưa được người hiệu chỉnh trên dev; các số này vẫn là dev set, không phải số công bố.

**Việc còn lại.** Báo cáo (`eval/reports/`) nằm ngoài git; bản sao lưu cục bộ nằm ngoài repo.

## Cờ giảm token và thời gian: kết quả âm, giữ tắt (16/12/2026)

**Phạm vi số liệu.** Tập dev, n = 33, profile `shipping_v2`, sinh `deepseek-flash`, judge `cerebras/gpt-oss-120b`, commit `da28fec`. A1 và A2 là hai lượt baseline (mọi cờ tắt), B là bundle: `dedupe_resent_articles`, `parallel_tools`, `calc_schema_on_demand`, `stable_tool_list`, `planner_round_cap_3`, lượt calc dự phòng không suy luận. A2 chỉ để đo nhiễu nên không chấm. Mỗi số chất lượng đến từ một lượt, không phải số công bố. Báo cáo đầy đủ: [dev-latency-ab](../eval/reports/dev-latency-ab-20261216T153919Z.md).

| | A1 | A2 | B |
|---|---|---|---|
| TTFT p50 / p95 (s) | 11,5 / 17,8 | 11,4 / 18,4 | 11,0 / 17,5 |
| Lời gọi planner mỗi câu | 2,82 | 3,09 | 2,85 |
| Input token mỗi câu | 27.085 | 30.282 | 24.757 |
| USD mỗi 1.000 câu | 3,58 | 3,79 | 3,48 |
| `behavior_ok` | 31/33 | không chấm | 31/33 |
| Điểm mềm | 0,907 | không chấm | 0,899 |
| Số lần `search_law` | 73 | 79 | 89 |
| Dừng vì hết ngân sách token | 8 | 13 | 0 |
| Dừng vì hết lượt tìm | 5 | 2 | 12 |

| Thời gian trung bình mỗi câu (s) | A1 | A2 | B |
|---|---|---|---|
| Các lời gọi planner | 6,81 | 6,87 | 6,71 |
| Công cụ | 1,06 | 1,08 | 0,79 |
| Bước trả lời tới chữ đầu | 3,74 | 3,91 | 4,07 |

**Kết luận.**
- Ngân sách token đang chặn vòng lặp. Giảm token mỗi vòng thì phần dôi ra được dùng để tìm thêm, nên số lời gọi planner và thời gian của chúng không đổi, và TTFT không giảm.
- TTFT: theo tiêu chí viết trước, p50 và p95 "đạt", nhưng mức giảm p95 (0,58 s) chỉ hơn nhiễu A-A (0,57 s). So cặp từng câu, B trừ trung bình A có trung vị +0,1 s (16 câu nhanh hơn, 17 câu chậm hơn), còn A1 và A2 lệch nhau trung vị 1,9 s mỗi câu. Coi là không đổi.
- Chi phí: **chưa kết luận** (mức giảm bằng nhiễu A-A).
- Chất lượng: không đổi trong phạm vi đo được.

**Quyết định.** Mọi cờ giữ mặc định tắt, không bật ở profile nào hay ở demo. Giữ log thời gian và token trong eval runner. Muốn thử lại thì phải chặn luôn phần ngân sách dôi ra (ngân sách token hoặc số lần tìm) và đặt tiêu chí mới trước khi đo.

## Cờ `planner_architecture=plan_once`: không đạt, giữ tắt (17/12/2026)

**Tag mã đã đo:** `plan-once-measured-20261217` (trỏ tới commit ghi nhật ký này trên `feat/planner-plan-once`). Mã `plan_once` (`agent/plan_once.py` và các sửa ở graph, agentic, tuning, search_state, composition) **không merge vào `main`**; muốn xem lại thì checkout tag. Runner `planner_arch_*` cũng chỉ có trên tag, vì nó đọc cờ `planner_architecture`.

**Phạm vi số liệu.** Tập dev 44 câu đóng băng (`eval/golden/DEV_FROZEN.md`; 11 câu q401–q411 đã duyệt), profile `shipping_v2`, sinh `deepseek-flash`, judge `cerebras/gpt-oss-120b`, embedder `@cf/baai/bge-m3`, rerank none. Một lượt mỗi nhánh. A và R đo đêm 16/12 (commit `e58f65e`); C1 và C2 đo đêm 17/12 trên `c64bebd` (lỗi vòng calc đã sửa). Judge chỉ chấm A và C1. Chi tiết: `eval/reports/dev-planner-arch-summary.md`.

**Ngưỡng viết trước (mục 6 của báo cáo bước 1, không đổi):**
1. p50 của C1 và C2 thấp hơn A ≥ 2,0 s.
1b. Trung vị hiệu theo cặp (A trừ trung bình C) ≥ 2,0 s.
2. p95 của C không cao hơn A quá 0,6 s.
3. behavior_ok không thấp hơn A; điểm mềm ≥ A − 0,03; không có vi phạm mới.
4. Chi phí/1000 câu ≤ 1,1 × A.
5. Không câu nào quá 2 lời gọi planner.

**Kết quả:**

| nhánh | p50 (s) | p95 (s) | lời gọi planner tối đa | chi phí/1000 (USD) | độ phủ điều bắt buộc | behavior_ok | điểm mềm |
|---|---|---|---|---|---|---|---|
| A | 9,53 | 21,13 | 5 | 3,686 | 0,978 | 42/44 | 0,926 |
| C1 | 7,80 | 14,75 | 2 | 2,931 | 0,939 | 41/44 | 0,880 |
| C2 | 7,27 | 14,11 | 2 | 2,758 | 0,930 | không chấm | không chấm |
| R | 8,34 | 14,57 | 3 | 2,833 | 0,908 | chưa chấm | — |

Cổng tìm kiếm (chạy đêm 16/12, trước khi sửa lỗi; không chạy lại): độ phủ A 0,961, C1 0,952, tụt 0,009 < 0,05, qua.

**Trượt tiêu chí nào:**
- 1: C1 trượt 1,73 s (sát ngưỡng, cách 0,27 s); C2 đạt 2,26 s.
- 1b: trượt rõ, 1,35 s.
- 3: trượt. behavior_ok C1 41/44 so với A 42/44; điểm mềm C1 0,880 so với ngưỡng 0,896 (cách 0,016).
- Đạt: 2, 4, 5.

**Đánh đổi:** so với A, C1 giảm chi phí 20% và C2 giảm 25%; TTFT p50 giảm 1,7 s (C1) đến 2,3 s (C2). Đổi lại, chất lượng trên judge kém hơn A ở tiêu chí 3.

**Về q402.** Trong lượt đo đầu (chưa sửa lỗi), C1 có cùng 1 vi phạm ở q402 nhưng vẫn behavior_ok. Trong lượt đo lại, judge đánh behavior_ok sai ở q402 (nói có thể kiện thẳng không cần hòa giải). Đây có thể là nhiễu của judge, vì chỉ có một lượt chấm và judge không chạy lại. Tôi không dựa vào q402 để kết luận; tiêu chí 3 chỉ trượt ở đúng câu này và điểm mềm.

**Lỗi tìm thấy sau khi đo lượt đầu.** Vòng calc dự phòng chạy sau lượt planner thứ hai, nên có câu dùng 3 lời gọi (trần 2). Đã sửa ở `c64bebd`, có test hồi quy. A và R không đổi. Sau khi sửa, tiêu chí 5 đạt.

**Quyết định: giữ nguyên, không bật `plan_once`** ở mọi profile. Kết quả không chứng minh được rằng đánh đổi chất lượng đáng với mức nhanh hơn. Không đổi ngưỡng để cho đạt. Không chạy held-out v2.

**Ứng viên còn lại.** R (cờ `planner_round_cap_2` có sẵn) cho p50 nhanh hơn A 1,2 s và p95 nhanh hơn 6,6 s, rẻ hơn; nhưng R chỉ đo một lượt, cũng không đạt tiêu chí 1 và 1b, và chưa có chấm judge. Các hướng còn lại được ghi trong `docs/BACKLOG.md`, mục M.
