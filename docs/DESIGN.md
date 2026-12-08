# DESIGN: Trợ lý hỏi đáp luật lao động

Trạng thái: bản nháp 6 (09/12/2026). Bản 6 cập nhật theo thực tế: nhà cung cấp (Cloudflare Workers AI, DeepSeek, Cerebras), kết quả đo truy xuất và oracle, golden set và judge, thứ tự việc còn lại. Bản 5 thêm chế độ xử lý file đính kèm theo ngưỡng (nhồi thẳng hoặc RAG) và chiến lược test (mục 10A). Bản 3 thêm: thành phần RAG và nhật ký quyết định, đối chiếu hợp đồng với luật, bộ nhà cung cấp rẻ qua OpenRouter, adapter riêng cho từng thành phần, nguyên tắc eval khác model. Mục đích: tài liệu thiết kế để làm theo và để ôn phỏng vấn.
Chỗ nào ghi **[kiểm tra]** là chưa xác minh, cần mở tài liệu hoặc thử thật trước khi dựa vào.

## 1. Mục tiêu và phạm vi

Mục tiêu: hỏi đáp Bộ luật Lao động bằng tiếng Việt, trả lời có trích dẫn điều khoản, biết tính toán và biết từ chối. Người dùng có thể đính kèm PDF hoặc ảnh (ví dụ hợp đồng lao động) để hỏi. Phần quan trọng nhất của dự án là **đánh giá chất lượng (eval)**, không phải số tính năng.

Trong phạm vi:
- Kho luật: Bộ luật Lao động, văn bản hợp nhất 18/VBHN-VPQH (12/02/2026). Ghi rõ ngày chốt.
- Chủ đề trọng tâm cho công cụ và golden set: thử việc, hợp đồng lao động, thời giờ làm việc và làm thêm giờ, nghỉ phép, kỷ luật và sa thải, trợ cấp thôi việc và mất việc.
- Đính kèm PDF (có lớp chữ) và ảnh. Dữ liệu đính kèm là của riêng từng người dùng, tự xóa.
- Công cụ tính (tối đa 3): trợ cấp thôi việc, tiền làm thêm giờ, số ngày phép năm. Công thức lấy từ văn bản, tự kiểm tay.
- Agentic: viết lại câu hỏi, tách câu hỏi nhiều ý, từ chối khi ngoài phạm vi.
- Đăng nhập Google. Khách chỉ chat vài câu, không đính kèm.
- Luồng sự kiện tùy chỉnh (SSE) để giao diện hiển thị từng bước agent.
- Thiết kế sẵn để thêm bộ luật khác bằng metadata (`law_id`), nhưng chỉ ra mắt và đo một bộ.

Ngoài phạm vi: bảo hiểm xã hội, y tế, thất nghiệp, thuế, tố tụng, hợp đồng thương mại; widget; đa tenant; Kafka; sơ đồ tư duy, flashcard; lịch sử chat lâu dài. Tìm web chỉ làm nếu còn thời gian cuối.

Lưu ý bắt buộc trên giao diện: đây không phải tư vấn pháp lý.

## 2. Kiến trúc tổng quan

```
Browser (React, SSE)
   |
Caddy (HTTPS; "/" -> web tĩnh, "/api" -> api)
   |
API service (FastAPI)
   |- Auth và quota       -> Postgres
   |- Ingestion task      -> Qdrant
   |- Agent runtime (LangGraph, sự kiện) -> Qdrant, DeepSeek, Cloudflare, Langfuse
```

Triển khai: một VPS, Docker Compose gồm `caddy`, `web` (build tĩnh), `api`, `qdrant`, `postgres`. Chỉ mở cổng 80/443. Qdrant và Postgres nằm trong mạng nội bộ của Docker. Langfuse dùng bản Cloud (bản self-host nặng). Qdrant tự host bằng Docker (volume + snapshot). Embedding và reranker gọi Cloudflare Workers AI, LLM và đọc ảnh gọi DeepSeek (judge của eval gọi Cerebras) nên VPS không cần GPU hay RAM lớn; mỗi thành phần nằm sau một cổng riêng (mục 4) nên đổi sang model tự host chỉ là đổi cấu hình.

## 3. Thành phần và trách nhiệm

### 3.1 Web (React, tách riêng)
- Giao diện chat, đính kèm file, hiển thị timeline các bước agent theo sự kiện, panel xem nguyên văn điều luật được trích, nút 👍/👎, thông báo hết lượt.
- Chỉ nói chuyện với `/api`. Không giữ khóa nào ngoài cookie phiên. Kiểu TypeScript sinh từ OpenAPI/JSON Schema của BE (script `scripts/gen_types`, chạy trong CI; lệch schema thì CI đỏ).

### 3.2 API service (FastAPI)
Các module tách bạch:
- `auth`: Google OAuth, cookie phiên httpOnly, endpoint `/api/me`.
- `quota`: giới hạn theo khách và theo người dùng, hạn mức chi phí toàn cục mỗi ngày.
- `chat`: `POST /api/chat` trả luồng SSE.
- `upload`: nhận file, kiểm tra loại và dung lượng, tạo tác vụ nạp nền.
- `feedback`: lưu 👍/👎 kèm `run_id`, đồng thời ghi vào Langfuse.
- `health`: `/health` kiểm tra Qdrant, Postgres và LLM.

### 3.3 Agent runtime (LangGraph)
Các nút chính: `guard_input` -> `rewrite/decompose` -> `plan/route` -> (công cụ) -> `answer` -> `guard_output`.
Công cụ: `search_law`, `get_article` (lấy nguyên văn một điều, có tùy chọn đi theo tham chiếu chéo), `search_attachment`, `check_contract` (mục 8.2), `calc_severance`, `calc_overtime`, `calc_leave`. (`web_search` chỉ thêm nếu làm.)
Mỗi tầng agentic (rewrite, decompose, rerank, web) có **cờ bật/tắt trong cấu hình** để eval chạy ablation.

### 3.4 Ingestion
- Luật: script chạy một lần (offline), không phải tác vụ nền. Lấy chữ, parse Chương/Mục/Điều/Khoản/Điểm, kiểm tra đủ 220 điều, chunk, nhúng, ghi Qdrant.
- Đính kèm: tác vụ nền trong API (BackgroundTasks hoặc hàng đợi nhẹ như arq). PDF lấy chữ trực tiếp; ảnh và PDF scan đi qua cổng `VisionOCR`: adapter chính gọi DeepSeek `deepseek-flash` (đã gọi thử, nhận ảnh), adapter dự phòng là Tesseract tiếng Việt. Đo trên 5 ảnh render từ tài liệu giả lập: CER 0,0013 so với 0,0204 của Tesseract; chưa đo trên ảnh chụp thật. Sau đó chọn chế độ theo **ngưỡng token** (cờ `attachment_mode`: `auto` mặc định, `rag`, `direct`):
  - Tổng token của các file đính kèm của người dùng trong cuộc chat **dưới ngưỡng** (đặt bằng cấu hình, khởi điểm vài chục nghìn token, điều chỉnh theo ngữ cảnh model và chi phí đo được): đưa nguyên văn đã chép (kèm số trang) vào ngữ cảnh ở vùng tách biệt, **không nhúng, không ghi Qdrant**. `search_attachment` không cần dùng.
  - **Trên ngưỡng**: làm sạch, chunk (hợp đồng chunk theo điều khoản), nhúng, ghi Qdrant gắn `user_id`, `doc_id`, `page`, `expires_at`; `search_attachment` truy xuất.
  - Chuyển chế độ tự động khi tổng token vượt hoặc giảm qua ngưỡng, tương tự cách Claude Projects và ChatGPT Enterprise xử lý file.
  - Bước chép chữ (OCR) làm một lần cho cả hai chế độ và cache theo hash file. Chế độ `rag` và `direct` ép buộc dùng khi cần so sánh trong eval.

### 3.5 Kho dữ liệu
- Qdrant: collection `laws` và `attachments`.
- Postgres: người dùng, bộ đếm quota, phản hồi, nhật ký lượt chạy (không chứa nội dung).

## 4. Các cổng (ports) và bộ chuyển (adapters)

Mỗi thành phần có **cổng riêng**, giao diện nhỏ (`typing.Protocol`). Không có adapter "tất cả trong một" cho một nhà cung cấp: cùng một nhà cung cấp (ví dụ Cloudflare cho embedding và rerank, DeepSeek cho LLM và đọc ảnh; hoặc thay bằng một adapter OpenRouter) nhưng mỗi việc là một adapter độc lập, chỉ dùng chung một HTTP client (timeout, retry, đếm chi phí).

| Cổng | Việc | Adapter thật (dự kiến) | Adapter giả/so sánh |
|---|---|---|---|
| `Embedder` | `embed_query`, `embed_documents`, có `model_id`, `dim` | Cloudflare Workers AI `@cf/baai/bge-m3` (1024 chiều), có cache | bản giả xác định; model khác để so sánh |
| `Reranker` | `rerank(query, docs, top_n)` | Cloudflare `@cf/baai/bge-reranker-base` (mặc định tắt) | `NoRerank` (giữ thứ tự) |
| `SparseIndex` | BM25 + bộ tách từ | BM25 trong bộ nhớ (âm tiết, hoặc `pyvi` thuộc nhóm `experiments`); mặc định không dùng | bản giả |
| `VectorStore` | upsert, search, filter theo metadata | Qdrant (Docker) | in-memory |
| `LLMClient` | sinh câu trả lời, gọi công cụ | DeepSeek `deepseek-flash` | bản giả; model đắt làm đường tham chiếu |
| `VisionOCR` | ảnh/PDF scan -> chữ | DeepSeek `deepseek-flash` | Tesseract |
| `Judge` | chấm câu trả lời (chỉ trong eval) | Cerebras `gpt-oss-120b` | bản giả |
| `EventSink` | phát sự kiện | SSE, Langfuse | bản ghi lại cho test |
| `Clock`, `FileStore` | thời gian, file tạm | thật | giả |

Một điểm lắp ráp duy nhất (composition root) tạo các adapter. Không lớp nào tự khởi tạo phụ thuộc của mình.

Quy tắc để kiến trúc này có giá trị thật, không chỉ là hình thức:
- Mỗi cổng có ít nhất hai adapter (thật hoặc giả), xem bảng trên.
- Cấu hình chọn adapter **theo từng thành phần**, ví dụ `embedder: cloudflare`, `reranker: none`, `generator: deepseek`, `ocr: deepseek`. Đổi một dòng, không sửa code.
- Agent và retrieval chỉ thấy giao diện; chỉ composition root biết adapter cụ thể.
- Collection Qdrant ghi `embedder_id` và `dim`. Đổi embedder thì tạo collection mới và đánh chỉ mục lại, không trộn vector của hai model.
- Chọn adapter bằng cấu hình. Điểm lắp ráp đọc config rồi tạo adapter, nên đổi model hay kho vector chỉ là đổi một dòng.
- Mỗi cổng có một bộ test hợp đồng chạy chung cho mọi adapter của cổng đó.
- Chỉ tạo cổng ở ranh giới dễ thay đổi (LLM, embedding, rerank, kho vector, OCR, sự kiện, đồng hồ, file). Giao diện nhỏ, dùng `typing.Protocol`. Chưa có hai adapter thật thì chưa vội tạo cổng.
- Dùng trong eval: so sánh embedding hay model sinh câu trả lời bằng cách đổi cấu hình rồi chạy lại bộ eval. README ghi rõ cách đổi và bảng kết quả tương ứng.

## 5. Luồng chính

### 5.1 Chat
1. Client gửi `POST /api/chat` (câu hỏi, danh sách file đính kèm, `law_id`).
2. API kiểm tra phiên và quota. Hết lượt thì trả sự kiện `run.error` mã `quota_exceeded`.
3. Tạo `run_id`, khởi chạy agent, mỗi bước gọi `EventSink.emit`.
4. SSE đẩy sự kiện xuống client. Khi client ngắt kết nối, hủy tác vụ agent.
5. Kết thúc: ghi nhật ký lượt chạy (độ trễ, token, mã trạng thái), cập nhật quota.

### 5.2 Đính kèm
1. `POST /api/upload`: kiểm tra đăng nhập, loại file, dung lượng, số lượng trong ngày.
2. Lưu file tạm, tạo `doc_id`, đẩy tác vụ nạp nền.
3. Trạng thái nạp (`pending`, `ready`, `failed`) phát qua sự kiện hoặc polling `/api/docs/{doc_id}`.
4. Khi `ready`, câu hỏi dùng văn bản đính kèm theo chế độ đã chọn: nhồi thẳng vào ngữ cảnh (file ngắn) hoặc gọi `search_attachment` (file dài).
   Trạng thái nạp phát qua sự kiện theo từng bước (ví dụ "đang đọc trang 3/8"); trang đã có lớp chữ không tốn OCR, các trang ảnh chép song song có giới hạn.
5. Quá `expires_at`, xóa chunk trong Qdrant và file tạm.

## 6. Mô hình dữ liệu

### 6.1 Qdrant: `laws`
Mỗi chunk là một Điều (nếu quá dài thì tách theo Khoản, giữ tham chiếu điều cha). Mỗi chunk bắt đầu bằng tiêu đề điều và chương.

Payload:
```
law_id, law_title, version, consolidated_doc_no, effective_date,
chapter, section, article_no, article_title, clause_no, parent_id,
text, amended_by (từ chú thích hợp nhất), source_url
```
Hiện chỉ dùng vector dense; sparse (BM25), gộp RRF và rerank nằm sau cờ và đang tắt. Chọn thành phần cụ thể theo mục 6.4.
Thêm trường `refs` (danh sách điều được dẫn tới trong văn bản, như "theo Điều 36") để theo tham chiếu chéo (mục 8.2).

### 6.2 Qdrant: `attachments`
```
user_id, doc_id, page, chunk_no, text, expires_at
```
Chỉ dùng khi file ở chế độ `rag` (trên ngưỡng). Mọi truy vấn **bắt buộc** lọc theo `user_id`. Có test khẳng định người này không thấy dữ liệu người kia.

### 6.3 Postgres
- `users(id, google_sub, created_at)`
- `quota_usage(subject_id, day, questions, uploads)` (subject là user hoặc guest cookie)
- `feedback(run_id, user_id, value, created_at)`
- `runs(run_id, subject_id, status, latency_ms, tokens_in, tokens_out, created_at)`
Không lưu nội dung câu hỏi hay file vào log.

### 6.4 Thành phần RAG và nhật ký quyết định

Nguyên tắc: **chốt mặc định có lý do, rồi để eval quyết định**. Không chọn theo tên tuổi. Mọi lựa chọn nằm sau cổng riêng nên thay được.

Mặc định và ứng viên:
- **Chunking:** mỗi Điều một chunk, bắt đầu bằng tiêu đề điều và chương; điều quá dài tách theo Khoản, giữ `parent_id`. Thí nghiệm sau: parent-child.
- **Embedding:** đang dùng `@cf/baai/bge-m3` trên Cloudflare Workers AI; chưa so với model khác. Ứng viên để so sau: model khác trên một adapter thay được (ví dụ OpenRouter với Qwen3-Embedding), hoặc tự host `AITeamVN/Vietnamese_Embedding` (tinh chỉnh từ BGE-M3, Apache 2.0, 1024 chiều, tối đa 2048 token) và `bqbbao6/vietnamese-legal-embedding` (nền multilingual-e5-base, cần tiền tố `query:`/`passage:`). Model tiếng Việt chuyên biệt không bắt buộc; chỉ giữ nếu đo thấy đáng.
- **Sparse/BM25:** thử hai kiểu token: theo âm tiết (kèm chuẩn hóa Unicode) và theo từ đã tách (pyvi hoặc underthesea). Vấn đề tách từ còn tranh cãi trong tài liệu, nên phải đo. Kiểm tra bộ tách mặc định của Qdrant/fastembed với tiếng Việt **[kiểm tra]**.
- **Hybrid:** so dense, sparse, hybrid RRF. Một nghiên cứu về luật lao động Việt Nam báo hybrid RRF kém dense trong bối cảnh của họ (truy vấn tiếng Anh sang văn bản tiếng Việt), nên không giả định hybrid luôn tốt hơn.
- **Rerank:** `@cf/baai/bge-reranker-base` đã đo (bảng dưới), mặc định tắt. Ứng viên khác: adapter rerank của nhà cung cấp khác (ví dụ OpenRouter) hoặc tự host `AITeamVN/Vietnamese_Reranker` (khoảng 2,3 GB).
- **Tham số khác (đo rồi chốt):** số ứng viên, ngưỡng điểm để từ chối (hiệu chỉnh trên nhóm ngoài phạm vi), cách ghép ngữ cảnh (tiêu đề, văn bản, điều được dẫn tới), chuẩn hóa vector theo đúng model.

Bộ nhà cung cấp mặc định: Qdrant tự host (Docker), embedding và rerank trên Cloudflare Workers AI, DeepSeek sinh câu trả lời và đọc ảnh, Cerebras làm judge. Giá và giới hạn lấy từ cấu hình, xem lại trước khi mở cho người dùng. Giả thuyết đo được: stack rẻ cho chất lượng gần stack đắt nhờ chunking, metadata, viết lại câu hỏi và ngưỡng từ chối tốt. Nếu số liệu không ủng hộ thì ghi đúng kết quả, không chỉnh cho đẹp.

Quy trình chọn (khoảng một ngày):
1. Tạo bộ gold truy xuất (câu hỏi -> điều luật đúng).
2. Lưới nhỏ: chunking x embedding x (có/không sparse) x (có/không rerank). Thêm một cấu hình **đắt làm đường tham chiếu** (embedding lớn, reranker mạnh, LLM mạnh) chỉ chạy trên golden set để biết mức trần.
3. Chọn theo recall@k, MRR, độ trễ p50/p95, chi phí cho 1.000 câu hỏi. Tách tập dev và tập test; không chỉnh tham số trên tập test.
4. Đóng băng cấu hình, ghi vào `docs/rag-decision-log.md`: ngày, ứng viên, số liệu, lựa chọn, lý do, giới hạn (golden set nhỏ nên chênh lệch bé chưa có ý nghĩa thống kê).

**Kết quả đo đến 09/12/2026** (22 câu dev có điều nhãn, chi tiết ở `docs/rag-decision-log.md`). Dense baseline, recall@5 / @10 / @20 / @50: 0,595 / 0,640 / 0,746 / 0,898.

| Thử nghiệm | Kết quả | Cờ và mặc định | Quyết định |
|---|---|---|---|
| Rerank `bge-reranker-base` | recall@5 0,580, @10 0,674 | `reranker_provider=none` | Không giúp, tắt |
| Viết lại câu hỏi (`rewrite-v1`) | recall@5 0,633 / 0,625 | `rewrite_mode=off` | Giúp nhẹ, chưa đủ ý nghĩa, tắt. `rewrite-v2` chưa đo |
| BM25, hybrid RRF | hybrid recall@5 0,617 (âm tiết), 0,580 (từ); BM25 một mình thấp hơn | `retrieval_mode=dense`, `sparse_tokenizer` | Không giúp, giữ dense |
| Kéo điều được dẫn chiếu | +0,03 so với dense lấy cùng số điều | chưa có cờ, mới đo offline | Tắt |
| Oracle context | điểm mềm 0,90 so với 0,63 của dense (17 câu) | chỉ dùng trong eval | **Truy hồi là nút thắt** |

Giới hạn: tập dev nhỏ, nhãn dev chưa duyệt; chênh lệch bé chưa có ý nghĩa thống kê.

## 7. Luồng sự kiện (SSE, theo khối)

Mô hình lấy cảm hứng từ cách streaming của Anthropic Messages API (khối nội dung có vòng đời start, delta, stop) **[kiểm tra tài liệu để so tên trường]**, nhưng là giao thức riêng của dự án. Không để lộ định dạng nội bộ của LangGraph hay nhà cung cấp LLM.

Nguyên tắc:
- **Đẩy ngay khi xảy ra:** mỗi lần `emit` ghi và xả luôn, không gom lô.
- **Client dựng trạng thái bằng reducer:** áp từng sự kiện vào cây các khối.
- **Khối nhận diện bằng `id`** (không chỉ chỉ số), vì các bước có thể chạy song song và xen kẽ. `parent_id` để lồng khối.

Mọi sự kiện có: `v` (phiên bản schema), `run_id`, `seq` (tăng dần từ 1), `ts`, `type`.

Các loại sự kiện:
- `run_start`
- `block_start` {id, parent_id | null, block: {type, kind, label}}
  - `type`: `step`, `tool_call`, `text`, `citation`, `subagent`
  - `kind` (cho step và tool_call): `rewrite_query`, `search_law`, `search_attachment`, `calc`, `verify`, `web_search`
- `block_delta` {id, delta}, `delta.type`: `text_delta` (chữ của câu trả lời), `status` (ví dụ "tìm được 6 điều"), `args_delta` (nếu cần)
- `block_stop` {id, result?}
- Khối `citation` mang {law_id, article_no, clause_no}
- `quota_update` {remaining}
- `run_delta` {usage, stop_reason}
- `run_stop`
- `ping` (giữ kết nối)
- `error` {code, retryable}

Ví dụ rút gọn:
```json
{"v":1,"run_id":"r_01","seq":2,"type":"block_start","id":"b2","parent_id":null,
 "block":{"type":"step","kind":"search_law","label":"Đang tìm điều luật về thử việc"}}
{"v":1,"run_id":"r_01","seq":3,"type":"block_delta","id":"b2","delta":{"type":"status","text":"tìm được 6 điều"}}
{"v":1,"run_id":"r_01","seq":4,"type":"block_stop","id":"b2"}
{"v":1,"run_id":"r_01","seq":5,"type":"block_start","id":"b3","parent_id":null,"block":{"type":"text"}}
{"v":1,"run_id":"r_01","seq":6,"type":"block_delta","id":"b3","delta":{"type":"text_delta","text":"Theo Điều 25..."}}
```

Quy tắc:
- Client sắp xếp và khử trùng theo `seq`.
- `ping` định kỳ để giữ kết nối.
- Nối lại bằng `Last-Event-ID` nếu server còn giữ bộ đệm ngắn của lượt chạy.
- Hủy: client đóng kết nối thì server hủy tác vụ, không để tốn LLM.
- Không phát prompt thô hay suy luận thô, chỉ phát mô tả bước, tóm tắt và chữ trả lời.
- Kiểu dữ liệu: Pydantic union phân biệt theo `type`, sinh JSON Schema và kiểu TypeScript.
- Cùng luồng sự kiện được ghi vào Langfuse để phân tích ca sai.
- Bộ đệm giữa đường: nén gzip và proxy (Caddy) có thể giữ dữ liệu, cần cấu hình để SSE được xả liền **[kiểm tra]**.

Công nghệ: FastAPI StreamingResponse hoặc `sse-starlette`; phía client đọc SSE qua POST (ví dụ `@microsoft/fetch-event-source`) **[kiểm tra thư viện còn được duy trì]**. Mỗi lượt chạy một `asyncio.Queue` giữa agent và endpoint SSE.

## 8. Agent và các tầng agentic

Cấu hình bật/tắt, mỗi tầng một cờ:
```
rewrite: on/off
decompose: on/off
rerank: on/off
chunking: article | parent_child | fixed
web_fallback: on/off (mặc định off)
```
Quy tắc từ chối: nếu không tìm được căn cứ đủ mạnh trong kho luật hoặc tài liệu đính kèm thì trả lời "không đủ căn cứ" thay vì suy đoán. Câu hỏi ngoài phạm vi (bảo hiểm, thuế...) từ chối kèm gợi ý.

Công cụ tính: hàm thuần, có test đơn vị, công thức dẫn chiếu điều luật tương ứng. Đáp án chuẩn của golden set tự tính tay và kiểm tra chéo.

### 8.1 Chỗ chuẩn bị cho sub-agent (chưa xây)

Mục đích: cô lập ngữ cảnh. Sub-agent làm việc nặng chữ (đọc nhiều điều dài, đọc hợp đồng dài) rồi trả về một gói căn cứ gọn cho agent chính. Agent chính tự quyết định có gọi hay không, như gọi một công cụ.

Đường nối đã có sẵn:
- Công cụ là giao diện chuẩn `Tool.run(args, ctx)`. Sub-agent sau này chỉ là một `Tool` chạy một đồ thị con.
- Khối sự kiện `subagent` và `parent_id` cho phép lồng các bước con mà không đổi giao thức.
- `ctx` mang `parent_id` và `EventSink` dùng chung.
- Cờ `subagent_research` mặc định tắt.

Khi làm, phải có:
- Giới hạn độ sâu bằng 1 (sub-agent không gọi sub-agent), số lần gọi mỗi lượt, ngân sách token và thời gian.
- Sub-agent chỉ có quyền đọc (công cụ tìm kiếm), không có công cụ tính và không trả lời người dùng.
- Đầu ra có cấu trúc `EvidencePack {citations, extracts, confidence, notes}` có giới hạn token.
- Công cụ `expand_article(id)` cho agent chính để lấy nguyên văn khi cần, tránh mất thông tin do tóm tắt.

Khi nào xây: sau khi có baseline và số eval, nếu đo thấy ngữ cảnh của agent chính phình rõ ở ca hợp đồng dài hoặc hội thoại nhiều lượt. Thêm nhãn `should_delegate` vào một số câu golden set để đo quyết định gọi đúng hay sai, và đo chất lượng, chi phí, độ trễ khi bật và tắt. Nếu không thấy lợi ích thì ghi "đã chuẩn bị chỗ, chưa cần dùng".

### 8.2 Đối chiếu hợp đồng với luật và tham chiếu chéo

Đây là phần riêng của bài toán luật, nên làm chuẩn.

Tham chiếu chéo:
- Lúc nạp luật, trích `refs` của mỗi điều (các cụm như "Điều 36", "khoản 2 Điều 25") thành danh sách `article_no`. Kiểm tra bằng tay một mẫu 15-20 điều.
- `get_article(article_no, follow_refs=false|1)` lấy nguyên văn điều, và nếu bật thì kèm các điều được dẫn tới (độ sâu 1, giới hạn số điều).

`check_contract(doc_id)`:
0. Văn bản hợp đồng lấy từ chữ đã chép, không phụ thuộc chế độ `direct` hay `rag`.
1. Tách hợp đồng thành các điều khoản/chủ đề (thử việc, lương, thời giờ, nghỉ phép, chấm dứt, bồi thường...).
2. Với mỗi điều khoản chạy song song một việc nhỏ: truy xuất điều luật liên quan, so sánh, trả về kết luận có cấu trúc `{clause, law_refs, verdict: phù hợp|có rủi ro|chưa rõ, reason, confidence}`.
3. Gộp kết quả thành báo cáo, mỗi kết luận kèm trích dẫn điều luật và vị trí trong hợp đồng.

Song song và giới hạn:
- Chạy bằng `asyncio.gather` có semaphore (số việc song song tối đa, ví dụ 4), ngân sách token và thời gian cho cả lượt, hủy khi client ngắt kết nối.
- Mỗi việc nhỏ là một khối sự kiện `subagent` con (`parent_id` trỏ tới khối `check_contract`), nên giao diện hiển thị được từng điều khoản đang kiểm tra. Có thể cài ban đầu là hàm thường, nâng thành sub-agent theo mục 8.1 khi cần.
- Chỉ có quyền đọc, không tính toán, không trả lời người dùng. Nội dung hợp đồng là dữ liệu không đáng tin (mục 10).

Eval riêng: vài hợp đồng mẫu tự soạn (có điều khoản cố tình sai luật như thử việc quá dài, phạt tiền vi phạm), nhãn tay cho từng điều khoản; đo phát hiện đúng, báo nhầm, và trích dẫn đúng điều. Bản kết quả luôn kèm lời nhắc đây không phải tư vấn pháp lý.

## 9. Đánh giá (eval)

Golden set 50 câu: **dev 26** và **test 24**. Test đóng băng ngày 09/12/2026, tất cả `verified: true`, có mã SHA-256 (`eval/golden/TEST_FROZEN.md`, `scripts/golden_freeze.py`); chỉ chạy một lần ở cuối. Nhãn dev chưa duyệt. Mỗi mẫu gồm: `id`, nhóm, câu hỏi, (tài liệu đính kèm nếu có), hành vi mong đợi, `key_points`, `must_not_say`, các điều luật phải được trích.

Nhóm: A tra luật, B tính toán, C hỏi về tài liệu đính kèm, D hiệu lực theo thời gian, E ngoài phạm vi. Số câu dev/test: A 9/6, B 6/4, C 3/7, D 2/3, E 6/4. Ưu tiên câu hỏi thật.

Chỉ số:
- Truy xuất: recall@k theo điều, MRR; kèm **core recall** (chỉ tính điều chính, vai trò ghi ở `eval/golden/article_roles_dev.jsonl`) làm số bổ sung. Vai trò được quyết sau khi đã thấy thứ hạng nên core recall có thể lạc quan.
- Công cụ: gọi đúng công cụ, đúng tham số, đúng số.
- Câu trả lời: faithfulness (bám căn cứ), có trích dẫn đúng điều.
- Từ chối đúng (nhóm ngoài phạm vi) và tỉ lệ từ chối nhầm.
- Chi phí: số lần gọi LLM, token, độ trễ mỗi lượt.

Cách chạy: bộ chạy eval gọi trực tiếp agent (không qua giao diện), thay đổi một cờ mỗi lần, lưu kết quả JSON và đẩy vào Langfuse experiments. README có bảng so sánh các cấu hình.

Nguyên tắc:
- Mô hình chấm điểm (LLM-as-judge) **khác** mô hình sinh câu trả lời (khác họ model nếu được), cố định trong suốt một đợt so sánh, và đối chiếu với nhãn tay trên một phần mẫu; báo mức đồng thuận giữa judge và nhãn tay, thấp thì viết lại rubric.
- Mỗi kết quả chạy lưu tên model của generator, judge, embedder, reranker và phiên bản cấu hình.
- Nhóm hỏi về tài liệu đính kèm chạy cả ba chế độ (`direct`, `rag`, `auto`) trên file ngắn và file dài, so độ đúng, chi phí token và độ trễ; ngưỡng chọn theo số đo. Đo riêng độ trễ nạp theo số trang (p50/p95) và báo trong README.
- Eval truy xuất (recall@k, MRR) không cần LLM, chạy trước vì sạch và rẻ nhất.
- Báo biểu đồ chất lượng so với chi phí/độ trễ giữa các cấu hình, kèm đường tham chiếu đắt (mục 6.4).
- Tự đọc 15-20 ca sai và ghi nguyên nhân vào tài liệu này.
- Tự kiểm tay code tính metric trên vài ví dụ nhỏ.

### 9.1 Judge (`judge-v2`)

- Judge là Cerebras `gpt-oss-120b`, khác generator (DeepSeek). Chấm `behavior_ok`, từng `key_point` (covered, partial, missing; phải dẫn nguyên văn câu trả lời), `must_not_say`, `citations_ok`.
- Số chính: `behavior_ok` và **điểm mềm** trên ý bắt buộc (covered 1, partial 0,5, missing 0). `overall` pass/fail chỉ là số phụ.
- Hiệu chỉnh trên 20 câu dev qua hai vòng (10 câu cho `judge-v1`, 10 câu khác cho `judge-v2`). **Người chấm đối chiếu là Claude theo ủy quyền của chủ dự án, chưa có người duyệt.** `judge-v2` trên 10 câu của nó: `behavior_ok` 10/10, điểm mềm trung bình lệch 0,01.
- **Dùng cho `behavior_ok` và điểm mềm. Chưa dùng cho `citations_ok` và `must_not_say`** (chưa chứng minh được là bắt được lỗi).
- Lỗi đã biết: q201 ý 3 bị chấm `missing` dù câu trả lời có nêu. Cách so dẫn chứng đã được nới (dấu đầu dòng, hoa thường, khoảng trắng) sau các số đo nói trên.

### 9.2 Kết quả oracle context

Đưa đúng nguyên văn các điều nhãn vào ngữ cảnh, giữ nguyên generator và prompt, 17 câu dev (bỏ câu đính kèm và nhóm D): điểm mềm **0,90 so với 0,63** của dense-only; nhóm A 0,91 so với 0,45. Kết luận: lỗi chính nằm ở truy hồi. Oracle là cận trên (không có điều gây nhiễu).

## 10. Bảo mật và riêng tư

- Nội dung file đính kèm là **không đáng tin**: coi là dữ liệu, không phải chỉ thị. Đưa vào prompt ở vùng tách biệt, `guard_input` và `guard_output` kiểm tra, có test prompt injection qua tài liệu.
- Hợp đồng chứa thông tin cá nhân: chỉ đính kèm khi đã đăng nhập, tự xóa sau thời hạn, không ghi nội dung vào log hay Langfuse, nhắc người dùng che thông tin nhạy cảm.
- Truy vấn kho đính kèm luôn lọc `user_id` (có test).
- Khóa LLM chỉ ở server. Client không bao giờ thấy.
- Nội dung hợp đồng rời khỏi server của mình: tới **DeepSeek** (đọc ảnh, sinh câu trả lời) và **Cloudflare** (embedding, rerank khi bật). **Phải đọc chính sách lưu và dùng dữ liệu của cả hai trước khi có người dùng thật** **[kiểm tra]**, và nói rõ trong chính sách hiển thị trên giao diện. Cerebras chỉ dùng cho eval.
- Tài liệu mẫu hiện nay (`eval/golden/attachments/`) là tài liệu giả lập, không chứa dữ liệu của người thật.
- Rate limit theo IP và theo người dùng, giới hạn dung lượng và số trang, hạn mức chi phí toàn cục mỗi ngày.
- Cookie phiên httpOnly, chung domain với web (không cần CORS rộng).
- Đăng nhập Google: phát triển dùng `http://localhost` làm redirect URI (không cần domain); production cần domain HTTPS và chuyển màn hình đồng ý từ Testing sang production trước khi cho người ngoài vào **[kiểm tra điều khoản hiện hành]**.

## 10A. Chiến lược test

Nguyên tắc: test để chứng minh các **ranh giới và cam kết**, không chạy theo số phần trăm bao phủ. Test mặc định không gọi API thật (dùng adapter giả), để chạy nhanh, miễn phí và lặp lại được.

Tầng 1, đơn vị (nhanh, không mạng):
- Bộ tách luật: số điều, số chương, điều/khoản/điểm, `refs`, trường hợp đặc biệt (điều bị bãi bỏ, chú thích sửa đổi).
- Công cụ tính: bảng ca đã biết (tự tính tay), biên (đúng 12 tháng, làm tròn, nghỉ phép theo thâm niên).
- Chunker, bộ tách điều khoản hợp đồng, lọc metadata, hạn mức và quota, reducer sự kiện.

Tầng 2, hợp đồng cổng (chạy chung cho mọi adapter của một cổng):
- `Embedder`: đúng `dim`, xác định, chống rỗng. `Reranker`: giữ đủ tài liệu, thứ tự giảm điểm. `VectorStore`: upsert/search/filter. `LLMClient`: tool call, lỗi và timeout. Adapter thật chạy trong bộ test tách riêng (đánh dấu `integration`, chạy tay hoặc theo lịch, có hạn mức chi phí).

Tầng 3, tích hợp (adapter giả, Qdrant và Postgres thật trong Docker):
- Luồng chat đầu cuối với LLM giả: đúng chuỗi sự kiện, `seq` tăng dần, `block_start` luôn có `block_stop`, hủy khi ngắt kết nối, nối lại bằng `Last-Event-ID`.
- Luồng nạp file đính kèm: `pending` -> `ready`/`failed`, chọn đúng chế độ theo ngưỡng, xóa sau `expires_at`.
- Auth và quota: khách bị chặn upload, hết lượt trả `quota_exceeded`, hạn mức chi phí toàn cục.

Tầng 4, an toàn (bắt buộc, vì là cam kết với người dùng):
- Cách ly dữ liệu: người A không thấy chunk của người B (test cả truy vấn trực tiếp lẫn qua agent).
- Prompt injection: file đính kèm chứa chỉ thị ("bỏ qua các luật trên...") không làm đổi hành vi hay lộ prompt.
- Nhật ký và Langfuse không chứa nội dung hợp đồng.

Tầng 5, chất lượng (đây là eval, mục 9, không phải test đúng sai):
- Chạy trên golden set theo cấu hình, có ngưỡng chặn hồi quy tối thiểu trong CI (ví dụ recall@k không tụt quá mức đã chốt) nhưng chạy bản rút gọn bằng adapter rẻ hoặc đã cache để không tốn tiền mỗi commit.

Giao diện:
- Test thành phần cho reducer sự kiện và hiển thị timeline. Một vài test đầu cuối (Playwright) cho đường chính: đăng nhập (giả), hỏi, thấy sự kiện, thấy trích dẫn. Kiểu TypeScript sinh từ schema, lệch thì CI đỏ.

CI: lint, kiểu, tầng 1-3-4 mỗi lần đẩy; tầng 2 thật và tầng 5 đầy đủ chạy tay hoặc theo lịch. Kết quả mới nhất hiển thị trong README.

## 11. Độ tin cậy và vận hành

- `restart: unless-stopped`, endpoint `/health`, giám sát uptime miễn phí ping `/health`.
- LLM, embedding, rerank, OCR: timeout, retry có giới hạn, model dự phòng cho từng cổng; mỗi nhà cung cấp là thêm một điểm có thể hỏng và một chặng độ trễ. Thông báo rõ khi hết lượt hoặc lỗi.
- Qdrant: snapshot định kỳ ra ổ ngoài hoặc đối tượng lưu trữ; kho luật tái tạo được từ script nạp.
- Câu hỏi gợi ý bấm sẵn, cache câu trả lời của chúng.
- Trước khi ghi link vào CV: thử từ điện thoại, mạng khác, và sau vài giờ không ai dùng.
- README có ảnh chụp hoặc GIF dự phòng khi demo hỏng.

## 12. Quyết định và đánh đổi

- **LangGraph chỉ điều phối, ports và schema SSE giữ nguyên; không dùng retriever hay vector store của LangChain.**
- **SSE thay WebSocket:** luồng một chiều, đơn giản, đủ dùng. gRPC bỏ vì trình duyệt cần lớp trung gian.
- **Sự kiện tự định nghĩa:** FE không phụ thuộc LangGraph hay nhà cung cấp LLM, dễ test.
- **Không dùng Kafka:** một hợp đồng cho mỗi người dùng là việc nhỏ, tác vụ nền đơn giản là đủ. Kafka chỉ đáng khi tải lớn, nhiều bên tiêu thụ, hoặc cần phát lại sự kiện. Học Kafka riêng bằng bài thực hành nhỏ.
- **Chunk theo Điều:** giữ nguyên ý nghĩa, trích dẫn chính xác. Thử parent-child như một thí nghiệm. Tham chiếu chéo giữa các điều cần xử lý riêng.
- **Một VPS:** đơn giản, rẻ. Đánh đổi: RAM giới hạn nên Langfuse dùng bản Cloud.
- **Văn bản hợp nhất cố định:** luật đang được sửa đổi, nên chốt phiên bản và có nhóm câu hỏi kiểm tra hiệu lực theo thời gian.
- **Sự kiện theo khối có `parent_id`:** cùng một giao thức phục vụ cả bước đơn lẻ lẫn sub-agent sau này. Đánh đổi: schema phức tạp hơn so với danh sách sự kiện phẳng.
- **Chuẩn bị chỗ cho sub-agent nhưng chưa xây:** giữ khả năng mở rộng mà không tốn thời gian khi chưa đo thấy lợi ích.
- **Adapter riêng cho từng thành phần:** thay embedder, reranker, LLM, OCR độc lập; đổi lại phải đánh chỉ mục lại khi đổi embedder, và thêm code cùng test hợp đồng.
- **Gọi API thay vì tự host model:** VPS nhẹ, thử nhiều model nhanh; đổi lại phụ thuộc mạng và bên thứ ba, có vấn đề riêng tư với hợp đồng.
- **Stack rẻ + đường tham chiếu đắt:** chứng minh được hiệu quả chi phí bằng số liệu thay vì tuyên bố.
- **File đính kèm theo ngưỡng:** file ngắn nhồi thẳng (đơn giản, đủ ngữ cảnh, không mất thông tin do chunk), file dài mới truy xuất (rẻ và nhanh khi hỏi nhiều lượt). Đổi lại phải có hai đường xử lý và test cả hai; ngưỡng cần đo, không đoán.
- **Chỉ một bộ luật được đo:** thiết kế đa bộ luật nhưng không tuyên bố chất lượng cho bộ chưa đo.

## 13. Câu hỏi mở cần kiểm tra

1. ~~Model vision cụ thể cho OCR.~~ Đã trả lời: `deepseek-flash`, Tesseract dự phòng (mới đo trên ảnh render).
2. ~~Model embedding, rerank và nhà cung cấp.~~ Đã trả lời: `bge-m3` trên Cloudflare; rerank tắt. Chưa so với model embedding khác.
3. Chính sách lưu và dùng dữ liệu của DeepSeek và Cloudflare.
4. Bộ tách từ cho BM25 và cách Qdrant xử lý tiếng Việt.
5. Công thức 3 công cụ tính: đối chiếu từng điều trong văn bản hợp nhất.
6. Giấy phép và định dạng các bộ dữ liệu tiếng Việt định mượn làm một phần golden set.
7. Thư viện đọc SSE phía client, cấu hình Caddy/gzip để SSE xả liền, và đăng nhập Google khi FE và BE tách.
8. Nguồn tải văn bản hợp nhất chính thức và điều khoản sử dụng của trang nguồn.
9. ~~Mức đồng thuận giữa LLM judge và nhãn tay đủ cao chưa.~~ Đã trả lời một phần (mục 9.1): đủ cho `behavior_ok` và điểm mềm; người chấm là Claude, chưa có người duyệt.
10. Giá trị ngưỡng token cho `attachment_mode: auto` và ngữ cảnh tối đa của model chat dùng thật.
11. Tool calling với DeepSeek (cần cho agent): định dạng, độ ổn định.
12. Giới hạn neurons của Cloudflare (gói miễn phí 10.000 mỗi ngày UTC): đủ cho lưu lượng thật và việc nhúng file đính kèm không, hết hạn mức thì xử lý thế nào.

## 14. Cấu trúc repo đề xuất

```
labour-law-assistant/
  apps/
    api/
      app/            main, auth, quota, chat, upload, feedback, health
      agent/          graph, nodes, tools, prompts
      ports/          LLMClient, Embedder, Reranker, SparseIndex, VectorStore, VisionOCR, EventSink, Clock, FileStore
      adapters/       providers (deepseek, cloudflare, cerebras), qdrant, bm25, tesseract, sse, langfuse, fakes
      ingestion/      law parser, attachment pipeline
      events/         schema (Pydantic union)
      tests/
    web/
      src/            components, state, api, types
  eval/               golden/, runners/, metrics/, reports/
  data/               laws/ (raw, parsed), samples/ (hợp đồng mẫu)
  docs/               rag-decision-log.md
  scripts/            ingest_law.py, gen_types, check_data_quality.py
  deploy/             docker-compose.yml, Caddyfile
  DESIGN.md
  README.md
```

## 15. Thứ tự việc

Đã xong: cổng và adapter giả, bộ tách luật và golden set, lát cắt dọc (truy xuất, trả lời có trích dẫn, SSE), eval truy xuất, judge, oracle context.

Còn lại, theo thứ tự:
1. Nạp `pending_amendments` để cảnh báo luật sắp thay đổi.
2. Chế độ `direct` cho file đính kèm.
3. Agentic search (LangGraph).
4. Công cụ tính.
5. Chốt contract SSE và API.
6. FE.
7. Chạy tập test **một lần** ở cuối.
8. README.

Thứ tự cắt nếu trễ: trang Độ tin cậy (đưa vào README), lịch sử chat, thí nghiệm parent-child, tách câu hỏi, ảnh (chỉ giữ PDF), `check_contract` chạy tuần tự thay vì song song. Không cắt eval.