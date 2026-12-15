# DESIGN: Trợ lý hỏi đáp luật lao động

Trạng thái: bản nháp 8 (10/12/2026). Bản 8 cập nhật tài liệu theo code đến ngày 10/12: cấu hình giao hàng, những phần đã xây và chưa xây, kết quả tập test đóng băng (mục 9.3) và giới hạn đã đo (mục 12.3). Bản 7 cập nhật phần backend API (chi tiết ở `docs/BACKEND.md`): lưu hội thoại (khách 7 ngày, người đăng nhập 30 ngày), cổng mới, bỏ nối lại SSE, thứ tự việc. Bản 6 cập nhật theo thực tế: nhà cung cấp (Cloudflare Workers AI, DeepSeek, Cerebras), kết quả đo truy xuất và oracle, golden set và judge, thứ tự việc còn lại; planner một lượt gọi thay cho rewrite/decompose riêng, thiết kế `guard_input`/`guard_output` và che PII, trạng thái triển khai, rủi ro dữ liệu. Bản 5 thêm chế độ xử lý file đính kèm theo ngưỡng (nhồi thẳng hoặc RAG) và chiến lược test (mục 10A). Bản 3 thêm: thành phần RAG và nhật ký quyết định, đối chiếu hợp đồng với luật, bộ nhà cung cấp rẻ qua OpenRouter, adapter riêng cho từng thành phần, nguyên tắc eval khác model. Mục đích: tài liệu thiết kế để làm theo và để ôn phỏng vấn.
Chỗ nào ghi **[kiểm tra]** là chưa xác minh, cần mở tài liệu hoặc thử thật trước khi dựa vào.

## 1. Mục tiêu và phạm vi

Mục tiêu: hỏi đáp Bộ luật Lao động bằng tiếng Việt, trả lời có trích dẫn điều khoản, biết tính toán và biết từ chối. Người dùng có thể đính kèm PDF hoặc ảnh (ví dụ hợp đồng lao động) để hỏi. Phần quan trọng nhất của dự án là **đánh giá chất lượng (eval)**, không phải số tính năng.

Trong phạm vi:
- Kho luật: Bộ luật Lao động, văn bản hợp nhất 18/VBHN-VPQH (12/02/2026). Ghi rõ ngày chốt.
- Chủ đề trọng tâm cho công cụ và golden set: thử việc, hợp đồng lao động, thời giờ làm việc và làm thêm giờ, nghỉ phép, kỷ luật và sa thải, trợ cấp thôi việc và mất việc.
- Đính kèm PDF (có lớp chữ) và ảnh. Dữ liệu đính kèm là của riêng từng người dùng, tự xóa.
- Công cụ tính (tối đa 3): trợ cấp thôi việc, tiền làm thêm giờ, số ngày phép năm. Công thức lấy từ văn bản, tự kiểm tay.
- Agentic: planner lập kế hoạch tìm (gồm viết lại và tách câu hỏi nhiều ý), tìm song song, từ chối khi ngoài phạm vi.
- Đăng nhập Google. Khách chỉ chat vài câu, không đính kèm.
- Luồng sự kiện tùy chỉnh (SSE) để giao diện hiển thị từng bước agent.
- Thiết kế sẵn để thêm bộ luật khác bằng metadata (`law_id`), nhưng chỉ ra mắt và đo một bộ.

Ngoài phạm vi: bảo hiểm xã hội, y tế, thất nghiệp, thuế, tố tụng, hợp đồng thương mại; widget; đa tenant; Kafka; sơ đồ tư duy, flashcard; lịch sử chat lâu dài (hội thoại khách giữ 7 ngày, người đăng nhập 30 ngày). Tìm web chỉ làm nếu còn thời gian cuối.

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
   |- Agent runtime (LangGraph, sự kiện) -> Qdrant, DeepSeek, Cloudflare
```

Triển khai: một VPS, Docker Compose gồm `caddy`, `web` (build tĩnh), `api`, `qdrant`, `postgres`. Chỉ mở cổng 80/443. Qdrant và Postgres nằm trong mạng nội bộ của Docker. Langfuse **chưa tích hợp** (dự kiến dùng bản Cloud vì bản self-host nặng). Qdrant tự host bằng Docker (volume + snapshot). Embedding và reranker gọi Cloudflare Workers AI, LLM và đọc ảnh gọi DeepSeek (judge của eval gọi Cerebras) nên VPS không cần GPU hay RAM lớn; mỗi thành phần nằm sau một cổng riêng (mục 4) nên đổi sang model tự host chỉ là đổi cấu hình.

## 3. Thành phần và trách nhiệm

### 3.1 Web (React, tách riêng)
- Giao diện chat, đính kèm file, hiển thị timeline các bước agent theo sự kiện, panel xem nguyên văn điều luật được trích, nút 👍/👎, thông báo hết lượt.
- Chỉ nói chuyện với `/api`. Không giữ khóa nào ngoài cookie phiên. Kiểu TypeScript sinh từ OpenAPI/JSON Schema của BE (script `scripts/gen_types`, chạy trong CI; lệch schema thì CI đỏ).

### 3.2 API service (FastAPI)
Các module tách bạch:
- `auth`: Google OAuth, cookie phiên httpOnly, endpoint `/api/me`.
- `quota`: giới hạn theo khách và theo người dùng, hạn mức chi phí toàn cục mỗi ngày.
- `chat`: `POST /api/chat` trả luồng SSE, `conversation_id` tùy chọn.
- `conversation`: xem, đổi tên và xóa hội thoại; tên tạm lấy từ câu hỏi đầu (đã che PII), cờ `auto_title` thì đặt tên bằng một lần gọi model ở nền; tự xóa sau 7 ngày (khách) hoặc 30 ngày (người đăng nhập) kể từ hoạt động cuối.
- `law`: `GET /api/laws/{law_id}/articles/{n}` cho panel trích dẫn.
- `upload`: nhận file, kiểm tra loại và dung lượng, tạo tác vụ nạp nền.
- `feedback`: lưu 👍/👎 kèm `run_id` (ghi sang Langfuse: chưa làm).
- `health`: `/health` (tiến trình sống), `/health/ready` (Qdrant, Postgres; không gọi LLM mỗi lần ping).

### 3.3 Agent runtime (LangGraph)
Luồng đích:

```
guard_input (quy tắc, không gọi LLM)
  -> planner (một lượt gọi LLM, structured output)
  -> thực thi các queries SONG SONG
  -> vòng lặp tìm bổ sung (chỉ khi chưa đủ căn cứ, tối đa 3-4 lượt)
  -> answer
  -> guard_output
```

Công cụ: `search_law`, `get_article` (lấy nguyên văn một điều, có tùy chọn đi theo tham chiếu chéo), `search_attachment`, `check_contract` (mục 8.2), `calc_severance`, `calc_overtime`, `calc_leave`. `search_attachment`, `check_contract` và `web_search` **đã thiết kế, chưa xây**.

**Planner** thay cho hai bước rewrite và decompose riêng. Đầu ra là một kế hoạch tìm kiếm, parse thành model Pydantic ngay tại biên:

| Trường | Nội dung |
|---|---|
| `intent` | `legal_qa`, `calc`, `check_contract`, `out_of_scope`, `chitchat` |
| `risk_flags` | danh sách: `injection`, `missing_info`, `out_of_scope` |
| `queries` | danh sách `{tool: search_law, law_id, q}` hoặc `{tool: get_article, law_id, article}` |
| `calc` | công cụ tính và tham số, hoặc `null` |
| `needs_attachment` | có cần nội dung file đính kèm không |

Lý do: ít round trip hơn; thêm `law_id`, công cụ hay sub-agent chỉ là mở rộng schema; rewrite riêng đo được chỉ giúp nhỏ (recall@10 0,640 -> 0,697).

Quy tắc thực thi, kiểm bằng code chứ không tin vào planner:
- Chỉ chạy công cụ nằm trong danh sách cho phép của `intent`, `law_id` có trong cấu hình, số query và số lượt có trần.
- Kế hoạch không parse được hoặc planner lỗi thì tìm dense bằng câu gốc.
- Số điều do planner đưa ra chỉ là gợi ý: phải `get_article` lấy nguyên văn rồi mới được dùng làm căn cứ (mục 12.1).
- Vòng lặp tìm bổ sung dùng lại vòng agentic đã xây. Chưa định nghĩa tiêu chí "chưa đủ" riêng và chưa ablation: trong vòng agentic model tự quyết định dừng; trong đường planner, vòng bổ sung chỉ chạy khi kế hoạch không tìm được điều nào.

**Cờ cấu hình:** planner mới, vòng lặp bổ sung, che PII, `guard_input`, `guard_output`, rerank, web đều bật/tắt riêng để chạy ablation. Một tầng chỉ bật mặc định khi bộ dev cho thấy đáng giá (điểm mềm, độ trễ, chi phí). Với guard và che PII, "đáng giá" đo thêm bằng bộ ca thử của guard (bắt đúng, chặn nhầm), và phải bật trước khi có người dùng thật. Các ràng buộc cứng (lọc `user_id`, danh sách công cụ cho phép, trần số lượt, giới hạn và kiểm tra file) luôn bật, không có cờ tắt.

**Trạng thái đến 10/12/2026.** Cấu hình giao hàng là profile `shipping` (`CLAUSECHECK_PROFILE=shipping`), dùng **vòng lặp agentic**, không dùng planner một lượt ở sơ đồ trên:

| Thành phần | Trong `shipping` | Ghi chú |
|---|---|---|
| `agentic` | bật | `plan-v0`, tối đa 3 lần tìm; công cụ tính có ngân sách riêng 2 lần |
| `calc_tools` | bật | `calc_severance` (Điều 46, 47), `calc_overtime` (Điều 98), `calc_leave` (Điều 113, 114) |
| `pending_amendments` | bật | ghi chú tự gắn khi điều tìm được nằm trong `data/laws/notes/pending_amendments.json`; không phải công cụ để model gọi |
| `input_guard`, `pii_masking` | bật | quy tắc, không gọi LLM (mục 10.1) |
| `streaming` | bật | chi tiết ở `docs/BACKEND.md` |
| `auto_title` | bật | thêm sau lần đóng băng và sau lần chạy test; ngoại lệ được chấp nhận: không đổi nội dung gửi cho model khi trả lời, runner eval tắt, chi phí tính vào ledger và trần chi; tốn thêm một lần gọi cho mỗi hội thoại mới |
| `planner`, `planner_supplement` | tắt | đã đo trên dev, không chọn |
| rerank, hybrid, rewrite | tắt | đã đo, mục 6.4 |
| `tool_step_reasoning` | `default` | tắt suy luận ở bước chọn công cụ đã đo trên dev, không chọn |
| prompt trả lời | `answer-v3` | markdown giới hạn, xưng hô trung tính, hai loại từ chối |

- Không chọn profile thì mọi tầng agentic tắt (mặc định của từng cờ không đổi).
- Hai cấu hình: **shipping (v1): đã đo ở `244750e`, 0,745 trên test** (tag `eval-frozen-244750e`). **shipping_v2 (chạy thật): chưa đo lại, sẽ đo khi có kinh phí.** v2 = v1 + cờ `persona_dam` + cờ `offtopic_skip` + cờ `followup_context`; prompt `answer-v3` và planner giữ nguyên văn, phần thêm là đoạn nối vào sau. `offtopic_skip`: vòng lập kế hoạch đầu tiên có thêm công cụ `no_search_needed(reason, reply)`; gọi nó thì lượt đó không tìm kiếm, không có khối bước, không kiểm trích dẫn, không tính vào hạn mức ngày (vẫn qua giới hạn tốc độ và trần chi phí), `intent` trong `RunLog` là `no_search_needed`. Có tệp đính kèm thì không có công cụ này; trong hội thoại chỉ đưa ra cho câu cảm ơn, tạm biệt, chào thuần túy (kiểm bằng code). Câu trả lời không tra cứu mà nêu số điều, khoản hoặc số hiệu luật thì bị thay bằng câu cố định và ghi log. Câu trả lời bị cắt vì chạm trần token đầu ra: người dùng nhận thông báo riêng và nút thử lại, được hoàn lượt (áp dụng cho mọi profile). `followup_context`: khi hội thoại đã có tin trước, đầu vào của vòng lập kế hoạch thêm một khối ngữ cảnh gồm tối đa 4 tin người dùng gần nhất (đã che PII, mỗi tin ≤400 ký tự), các số điều đã tìm hoặc dùng trong cả hội thoại (từ dữ liệu đã lưu) và ≤300 ký tự đầu của câu trả lời gần nhất; cả khối ≤2300 ký tự (khoảng 1000 token), vượt thì bỏ tin cũ nhất. Khối này dựng từ toàn bộ tin đã lưu, không từ cửa sổ lịch sử của bước trả lời. Không có tệp đính kèm trong đó, nhưng câu trả lời trước có thể đã trích tệp. Câu đầu tiên và cờ tắt thì đầu vào như cũ. Chi phí v2: chưa đo trên dev. **Giới hạn:** câu lạc đề xử lý bằng agent, chưa có số đo độ chính xác. Bảng trên là `shipping` (v1). **Thêm sau (12/2026), cũng chỉ ở v2:** `xref_agentic` (kết quả `search_law` ghi tối đa 4 điều mà mỗi điều dẫn tới, chỉ số và tiêu đề; model tự đọc bằng `read_articles`, tối đa 3 điều mỗi lần và 3 lần mỗi câu, không tính vào trần tìm; thay cho `xref_expand`, vốn tự lấy thêm và nay tắt), `max_search_calls=4` (v1: 3), `limit_notice` (hết lượt thì khối đánh giá ghi "đã hết lượt tìm, trả lời với căn cứ hiện có"), `flag_unverified` (điều được trích mà không nằm trong phần đã đọc có khối `citation` kèm `unverified: true`, giao diện không hiện thành trích dẫn và không lưu). Chưa chạy với model thật, chưa đo.
- Đính kèm: chỉ có chế độ `direct`. Quá `attachment_direct_max_tokens` (30.000) thì 422.
- Công cụ tính: **[kiểm tra]** ba chỗ luật giao Chính phủ nên chưa đối chiếu nghị định: làm tròn tháng lẻ (trợ cấp), cách tính 20% làm thêm ban đêm, làm tròn ngày phép lẻ; quy đổi lương tháng ra lương giờ để người dùng cung cấp.
- Planner một lượt (`submit_plan`: `intent`, `risk_flags`, `queries`, `calc`, `needs_attachment`) đã xây, tắt. Code ép công cụ theo `intent`, `law_id` trong cấu hình và trần số query. `intent` ghi vào `RunLog`.
- **Đã thiết kế, chưa xây:** router theo `intent` (mới chặn công cụ theo `intent`), `guard_output`, `check_contract`, `search_attachment` và chế độ `rag`, sub-agent, `web_search`, Langfuse.

### 3.3a Sơ đồ vòng lặp agent và thứ tự xử lý một câu hỏi

Vòng lặp agent (`agent/graph.py`, `agent/agentic.py`). Giới hạn lấy từ `app/config.py` ở profile `shipping_v2`; `shipping` (v1) cho 3 lần tìm. Nhánh xã giao (`no_search_needed`) và lượt tính thêm (`reserve_calc_round`) chỉ có ở v2. Dense fallback chạy khi quá 60 giây tìm kiếm hoặc bước lập kế hoạch lỗi và chưa tìm được điều nào.

```mermaid
flowchart TD
    Q["Question after guard"] --> P["Plan: model picks tools"]
    P -->|"small talk, v2 only"| NS["Reply without search"]
    P -->|"no tools asked"| EN["stop: enough"]
    P -->|"tools asked"| T
    P -.->|"60 s or planner error"| FB["Dense search if nothing found"]
    subgraph T["Run tools"]
        S["search_law, get_article: max 4"]
        R["read_articles: max 3 calls"]
        K["calc_*: max 2 calls"]
    end
    T --> L{"Limit reached?"}
    L -->|"no, evaluate"| P
    L -->|"4 searches used"| TL["tool_limit"]
    L -->|"30,000 planner tokens"| TB["token_budget"]
    TL --> CR{"No calc ran yet?"}
    TB --> CR
    CR -->|"yes (v2)"| XC["One extra calc call"]
    CR -->|no| A
    XC --> A
    EN --> A["Answer with found articles"]
    FB --> A
```

Điều kiện dừng: `stop: enough` là model không gọi thêm công cụ (hoặc không còn gì để thử); `tool_limit` là đã dùng hết lượt `search_law` và `get_article`; `token_budget` là bước lập kế hoạch đã dùng 30.000 token (không tính chữ của các điều đã lấy), kiểm trước. `time_budget` (60 giây, chỉ cho bước tìm) và `planner_error` đi qua dense fallback.

Thứ tự xử lý một câu hỏi ở `POST /api/chat`:

1. Middleware (`app/main.py`, `create_app`; cái thêm sau cùng ở ngoài cùng): `ClientAddressMiddleware` (IP thật qua proxy tin cậy), `RequestContextMiddleware` (request id, log), `OriginMiddleware` (403 nếu origin lạ), `RateLimitMiddleware` (429).
2. Route (`app/chat/router.py`): `current_subject` (khách theo cookie hoặc người đăng nhập), rồi `with_consent` (`app/consent/router.py`; 403 `consent_required`).
3. `ChatService.open` (`app/chat/service.py`): nạp tệp đính kèm, mở hội thoại (404 không có, 409 đang chạy). Lỗi ở đây là lỗi HTTP, trước khi stream mở.
4. `ChatService._admit_and_answer`: `quota.consume` (sự kiện lỗi `quota_exceeded`), rồi `screener.screen` (guard; sự kiện lỗi `input_blocked`, không hoàn lượt), mở hội thoại và đặt tên ở nền, `run_start`, `quota_update`.
5. `ChatService._answer`: `AnswerPipeline.run` (`agent/answer.py`) trong giới hạn `run_max_seconds` (240 giây): `agent.search` (vòng lặp ở trên), `_generate` (câu trả lời, stream), `_publish` (kiểm trích dẫn, khôi phục PII). Mỗi lần gọi tốn tiền qua `UsageMeter.check` (`adapters/providers/usage.py`) so với trần mỗi lượt và trần mỗi ngày; vượt thì `budget_exceeded` và hoàn lượt (như `upstream_error`, `internal_error`).
6. `ChatService._settle`, chạy dù lượt kết thúc thế nào: `_store_reply` (tin nhắn vào Postgres), `_free_conversation`, `_record` (dòng `runs` và cộng `daily_cost`).

Thành phần ngoài trong luồng này: Cloudflare Workers AI nhúng câu truy vấn của `search_law`; Qdrant giữ chỉ mục luật; DeepSeek chạy bước chọn công cụ, viết câu trả lời và đặt tên hội thoại (OCR của DeepSeek chỉ chạy lúc tải file lên). Postgres giữ đồng ý, hạn mức, hội thoại, tin nhắn, `runs`, `daily_cost`, người dùng, phản hồi và metadata tài liệu.

### 3.4 Ingestion
- Luật: script chạy một lần (offline), không phải tác vụ nền. Lấy chữ, parse Chương/Mục/Điều/Khoản/Điểm, kiểm tra đủ 220 điều, chunk, nhúng, ghi Qdrant.
- Đính kèm: tác vụ nền trong API (BackgroundTasks hoặc hàng đợi nhẹ như arq). PDF lấy chữ trực tiếp; ảnh và PDF scan đi qua cổng `VisionOCR`: adapter chính gọi DeepSeek `deepseek-flash` (đã gọi thử, nhận ảnh), adapter dự phòng là Tesseract tiếng Việt. Đo trên 5 ảnh render từ tài liệu giả lập: CER 0,0013 so với 0,0204 của Tesseract; chưa đo trên ảnh chụp thật. **Hiện chỉ có chế độ `direct`.** Thiết kế đích, chưa xây, là chọn chế độ theo **ngưỡng token** (cờ `attachment_mode`: `auto`, `rag`, `direct`):
  - Tổng token của các file đính kèm của người dùng trong cuộc chat **dưới ngưỡng** (đặt bằng cấu hình, khởi điểm vài chục nghìn token, điều chỉnh theo ngữ cảnh model và chi phí đo được): đưa nguyên văn đã chép (kèm số trang) vào ngữ cảnh ở vùng tách biệt, **không nhúng, không ghi Qdrant**. `search_attachment` không cần dùng.
  - **Trên ngưỡng**: làm sạch, chunk (hợp đồng chunk theo điều khoản), nhúng, ghi Qdrant gắn `user_id`, `doc_id`, `page`, `expires_at`; `search_attachment` truy xuất.
  - Chuyển chế độ tự động khi tổng token vượt hoặc giảm qua ngưỡng, tương tự cách Claude Projects và ChatGPT Enterprise xử lý file.
  - Bước chép chữ (OCR) làm một lần cho cả hai chế độ và cache theo hash file. Chế độ `rag` và `direct` ép buộc dùng khi cần so sánh trong eval.

### 3.5 Kho dữ liệu
- Qdrant: collection `laws` và `attachments`.
- Postgres: người dùng, bộ đếm quota, phản hồi, nhật ký lượt chạy (không chứa nội dung), tài liệu đính kèm (trạng thái), hội thoại và tin nhắn.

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
| `EventSink` | phát sự kiện | SSE (hàng đợi) | bản ghi lại cho test; Langfuse chưa làm |
| `InputGuard` | kiểm tra, che PII, gắn cờ đầu vào (mục 10.1) | bộ quy tắc tự viết (mặc định) | bản giả; sau này adapter cho thư viện ngoài (LLM Guard, Presidio) |
| `Clock`, `FileStore` | thời gian, file tạm | thật | giả |
| `IdentityProvider` | đổi `code` OAuth lấy danh tính | Google | bản giả |
| `UserRepository`, `QuotaRepository`, `RunLog`, `FeedbackRepository` | người dùng, lượt và chi phí, nhật ký lượt chạy, phản hồi | Postgres | in-memory |
| `DocumentRepository`, `ConversationRepository` | tài liệu đính kèm; hội thoại và tin nhắn | Postgres | in-memory |
| `DailyCostRepository` | chi phí theo ngày | Postgres | in-memory |
| `ReadinessProbe`, `UsageMeter` | kiểm phụ thuộc; đếm và chặn chi phí | Postgres, Qdrant; bộ đếm trong tiến trình | bản giả |

Một điểm lắp ráp duy nhất (composition root) tạo các adapter. Không lớp nào tự khởi tạo phụ thuộc của mình.

Quy tắc để kiến trúc này có giá trị thật, không chỉ là hình thức:
- Mỗi cổng có ít nhất hai adapter (thật hoặc giả), xem bảng trên. `LLMClient` có thêm các cổng con cho streaming, gọi công cụ và gọi phụ có giới hạn riêng (đặt tên hội thoại).
- Cấu hình chọn adapter **theo từng thành phần**, ví dụ `embedder: cloudflare`, `reranker: none`, `generator: deepseek`, `ocr: deepseek`. Đổi một dòng, không sửa code.
- Agent và retrieval chỉ thấy giao diện; chỉ composition root biết adapter cụ thể.
- Collection Qdrant ghi `embedder_id` và `dim`. Đổi embedder thì tạo collection mới và đánh chỉ mục lại, không trộn vector của hai model.
- Chọn adapter bằng cấu hình. Điểm lắp ráp đọc config rồi tạo adapter, nên đổi model hay kho vector chỉ là đổi một dòng.
- Mỗi cổng có một bộ test hợp đồng chạy chung cho mọi adapter của cổng đó.
- Chỉ tạo cổng ở ranh giới dễ thay đổi (LLM, embedding, rerank, kho vector, OCR, sự kiện, đồng hồ, file, guard, danh tính, kho dữ liệu Postgres). Giao diện nhỏ, dùng `typing.Protocol`. Chưa có hai adapter thật thì chưa vội tạo cổng.
- Dùng trong eval: so sánh embedding hay model sinh câu trả lời bằng cách đổi cấu hình rồi chạy lại bộ eval. README ghi rõ cách đổi và bảng kết quả tương ứng.

## 5. Luồng chính

### 5.1 Chat
1. Client gửi `POST /api/chat` (câu hỏi, danh sách file đính kèm, `law_id`, `conversation_id` tùy chọn).
2. API kiểm tra phiên, quyền sở hữu hội thoại (sai thì 404), `InputGuard` và quota. Hội thoại đang có lượt chạy thì 409 `conversation_busy`. Hết lượt thì trả sự kiện `error` mã `quota_exceeded`.
3. Tạo `run_id`, nạp N tin gần nhất theo ngân sách token, khởi chạy agent theo luồng ở mục 3.3 (bắt đầu từ `guard_input`; đồ thị không có checkpointer), mỗi bước gọi `EventSink.emit`.
4. SSE đẩy sự kiện xuống client. Khi client ngắt kết nối, hủy tác vụ agent.
5. Kết thúc: ghi nhật ký lượt chạy (độ trễ, token, mã trạng thái), cập nhật quota, lưu tin trả lời (`complete`, `partial`, `cancelled` hoặc `error`) kèm tham chiếu trích dẫn. Hoàn lượt khi lỗi hệ thống hoặc nhà cung cấp; không hoàn khi client hủy hoặc guard chặn.

### 5.2 Đính kèm
1. `POST /api/upload`: kiểm tra đăng nhập, loại file, dung lượng, số trang, số lượt tải trong ngày.
2. Lưu file vào `FileStore`, tạo `doc_id`, nạp nền trong tiến trình API.
3. Trạng thái nạp (`pending`, `ready`, `failed`) và số trang đã đọc lấy bằng polling `GET /api/docs/{doc_id}`. Trang đã có lớp chữ không tốn OCR; trang ảnh chép song song có giới hạn.
4. Khi `ready`, câu hỏi kèm `document_ids` đưa nguyên văn đã chép vào vùng riêng của prompt trả lời (chế độ `direct`). `search_attachment` cho file dài chưa xây.
5. Quá `expires_at` (24 giờ), tác vụ dọn xóa bản ghi và file.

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

### 6.2 Qdrant: `attachments` (đã thiết kế, chưa xây)
```
user_id, doc_id, page, chunk_no, text, expires_at
```
Chỉ dùng khi file ở chế độ `rag` (trên ngưỡng). Mọi truy vấn **bắt buộc** lọc theo `user_id`. Có test khẳng định người này không thấy dữ liệu người kia.

### 6.3 Postgres
- `users(id, google_sub, created_at)`
- `quota_usage(subject_id, day, questions, uploads)` (subject là user hoặc guest cookie)
- `feedback(run_id, subject_id, value, created_at)` (khách cũng đánh giá được lượt của mình)
- `runs(run_id, subject_id, status, latency_ms, tokens_in, tokens_out, intent, tool_calls, label, created_at, cache_hit_tokens, cache_miss_tokens, llm_calls, timings)` (`label`: `chat` hoặc `title`; của kế hoạch tìm chỉ lưu `intent` và số lượt gọi công cụ)
- `daily_cost`: chi phí, neurons và token trúng/trượt cache theo ngày
- `documents(doc_id, user_id, status, error_code, filename, pages, pages_done, tokens, sha256, created_at, expires_at)`
- `conversations(id, subject_id, active_run_id, locked_until, created_at, updated_at, expires_at, preview, title, title_locked)` (`preview` là phần đầu câu hỏi đầu tiên, tối đa 80 ký tự; `title_locked` khi chủ đã tự đổi tên)
- `messages(id, conversation_id, run_id, role, content, status, citations, article_ids, created_at)`; `status`: `complete`, `partial`, `cancelled`, `error`; `citations` chỉ là tham chiếu `{law_id, article_no, clause_no}`, không lưu nguyên văn; `article_ids` là số các điều mà lượt đó tìm được

`messages.content` là chỗ duy nhất trong Postgres lưu nội dung hội thoại, lưu văn bản gốc (che PII chỉ áp dụng trên đường gửi tới nhà cung cấp, mục 10.1e), tự xóa sau 7 ngày (khách) hoặc 30 ngày (người đăng nhập) kể từ hoạt động cuối, người dùng xóa được. Không ghi nội dung câu hỏi, câu trả lời hay file vào log và Langfuse.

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

**Kết quả đo truy hồi và thử nghiệm sớm** (22 câu dev có điều nhãn tại thời điểm đo; bộ dev nay có 28 câu; đo trên đường không streaming, chi tiết ở `docs/rag-decision-log.md`). Dense baseline, recall@5 / @10 / @20 / @50: 0,595 / 0,640 / 0,746 / 0,898.

| Thử nghiệm | Kết quả | Cờ và mặc định | Quyết định |
|---|---|---|---|
| Rerank `bge-reranker-base` | recall@5 0,580, @10 0,674 | `rerank=false` | Không giúp, tắt. Đo lại 11/12/2026 ở nhật ký |
| Viết lại câu hỏi (`rewrite-v1`) | recall@5 0,633 / 0,625 | `rewrite_mode=off` | Giúp nhẹ, chưa đủ ý nghĩa, tắt. `rewrite-v2` chưa đo |
| BM25, hybrid RRF | hybrid recall@5 0,617 (âm tiết), 0,580 (từ); BM25 một mình thấp hơn | `hybrid_search=false`, `sparse_tokenizer` | Không giúp, giữ dense. Đo lại 11/12/2026 ở nhật ký |
| Kéo điều được dẫn chiếu | +0,03 so với dense lấy cùng số điều | chưa có cờ, mới đo offline | Tắt |
| Agentic search (`plan-v1`) | recall cả ngữ cảnh 0,883 so với 0,674 của dense cùng số điều; điểm mềm 0,79 so với 0,68 (21 câu, dense top 5: 0,60); USD/1000 câu 2,83 so với 1,30 và giây trung vị 8,9 so với 5,1 (dense top 5). Số lạc quan, xem mục 12.1 | `agentic` (mặc định tắt) | **Bật trong `shipping`** (với `plan-v0`) |
| Ablation prompt planner | bảng ablation bên dưới | `agent_prompt_version=plan-v0`, `agent_max_tool_calls=3` | Chốt `plan-v0` trần 3 |
| Planner một lượt, tìm song song (28 câu dev, `answer-v3`, streaming) | điểm mềm 0,759, `behavior_ok` 27/28, đạt 15/28, 2,17 USD/1000 câu; vòng agentic trên cùng bộ: 0,868, 28/28, 3,81 USD | `planner` | Không chọn, tắt |
| Oracle context | điểm mềm 0,90 so với 0,63 của dense (17 câu) | chỉ dùng trong eval | **Truy hồi là nút thắt** |

Ablation prompt planner và trần số lần gọi (22 câu dev, 2 lượt mỗi biến thể; điểm mềm n=18):

| Điều kiện | recall cả ngữ cảnh full / core | điểm mềm TB | chạm trần | USD / 1000 câu |
|---|---|---|---|---|
| dense top 5 | 0,595 / 0,644 | 0,642 | | 1,30 |
| `plan-v0`, trần 3 | 0,871 / 0,883 | 0,756 | 75% | 2,62 |
| `plan-v1`, trần 3 | 0,883 / 0,879 | 0,789 | 80% | 2,82 |
| `plan-v2`, trần 3 | 0,873 / 0,890 | 0,764 | 86% | 2,92 |
| `plan-v0`, trần 4 | 0,877 / 0,905 | chưa chấm | 48% | 3,29 |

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
- `block_start` {id, parent_id | null, block: {type, kind, label, status}}
  - `type`: `step`, `tool_call`, `text`, `citation`, `subagent`
  - `kind` (cho step và tool_call): `guard`, `rewrite_query`, `plan`, `evaluate`, `search_law`, `get_article`, `read`, `search_attachment`, `calc`, `verify`, `web_search`
- `block_delta` {id, delta}, `delta.type`: `text_delta` (chữ của câu trả lời), `status` (chữ chi tiết; khi một bước kết thúc còn mang `label`, `step_status`: `done` hoặc `error`, và `article_ids` là số điều bước đó tìm được), `args_delta` (nếu cần)
- `block_stop` {id}: closes the block; it carries no result (the outcome of a step is a `status` delta, the answer is the `text` blocks)
- Khối `citation` mang {law_id, article_no, clause_no}
- `quota_update` {remaining}
- `title` {conversation_id, title}: tên hội thoại mới, chỉ phát khi luồng còn mở
- `run_delta` {usage, stop_reason}
- `run_stop`
- `ping` (giữ kết nối)
- `error` {code, message, retryable}: `message` là câu tiếng Việt hiển thị cho người dùng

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
- Không nối lại luồng. Mất kết nối thì client lấy tin đã lưu bằng `GET /api/conversations/{id}`.
- Hủy: client đóng kết nối thì server hủy tác vụ, không để tốn LLM.
- Không phát prompt thô hay suy luận thô, chỉ phát mô tả bước, tóm tắt và chữ trả lời.
- Kiểu dữ liệu: Pydantic union phân biệt theo `type`, sinh JSON Schema và kiểu TypeScript.
- Ghi cùng luồng sự kiện vào Langfuse để phân tích ca sai: **chưa làm**.
- Bộ đệm giữa đường: Caddy chuyển `/api/*` với `flush_interval -1` và không nén; `scripts/check_edge.sh` kiểm điều này.

Công nghệ: `sse-starlette`; giao diện tự đọc SSE qua POST (`apps/web/src/sse/`). Mỗi lượt chạy một hàng đợi giữa agent và endpoint SSE.

## 8. Agent và các tầng agentic

Cấu hình bật/tắt, mỗi tầng một cờ (đặt bằng biến môi trường `CLAUSECHECK_<TÊN CỜ>`):
```
agentic, calc_tools, pending_amendments      mặc định off; shipping: on
planner, planner_supplement                  off
input_guard, pii_masking, streaming          mặc định on
auto_title                                   mặc định off; shipping: on
hybrid_search, rerank, explicit_article_lookup     off (chỉ bật qua env)
user_article_hint                            mặc định off; shipping_v2: on (thử 4 câu, chưa đo)
retrieval_mode, reranker_provider, rewrite_mode    dense, none, off
tool_step_reasoning                          default | none | low
chưa xây: output_guard, web_fallback, subagent_research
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
- (đã xây) `get_article(article_no, follow_refs=false|1)` lấy nguyên văn điều, và nếu bật thì kèm các điều được dẫn tới (độ sâu 1, giới hạn số điều).
- (đã xây, cờ `xref_agentic`) `read_articles(article_ids)` lấy toàn văn tối đa 3 điều đã thấy trong kết quả hoặc dòng "Dẫn tới" của câu hỏi này.
- (đã xây, cờ `calc_assumptions`) công cụ `calc_*` tự đặt mặc định cho tham số tùy chọn và trả danh sách giả định kèm nguồn (người dùng, mặc định, model đặt); câu trả lời phải nêu giả định cạnh con số. Mặc định 208 giờ/tháng là **[kiểm tra]**.

`check_contract(doc_id)` (**đã thiết kế, chưa xây**; hiện người dùng hỏi trực tiếp về file ở chế độ `direct`):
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

Golden set có nhãn dùng để đo: **dev 28** và **test 24** (`questions.jsonl` còn các câu chưa chia tập). Test đóng băng ngày 09/12/2026, tất cả `verified: true`, có mã SHA-256 (`eval/golden/TEST_FROZEN.md`, `scripts/golden_freeze.py`) và đã chạy một lần (mục 9.3). Nhãn dev chưa duyệt. Mỗi mẫu gồm: `id`, nhóm, câu hỏi, (tài liệu đính kèm nếu có), hành vi mong đợi, `key_points`, `must_not_say`, các điều luật phải được trích.

Nhóm: A tra luật, B tính toán, C hỏi về tài liệu đính kèm, D hiệu lực theo thời gian, E ngoài phạm vi. Số câu dev/test: A 9/6, B 6/4, C 3/7, D 2/3, E 8/4. Ưu tiên câu hỏi thật.

Chỉ số:
- Truy xuất: recall@k theo điều, MRR; kèm **core recall** (chỉ tính điều chính, vai trò ghi ở `eval/golden/article_roles_dev.jsonl`) làm số bổ sung. Vai trò được quyết sau khi đã thấy thứ hạng nên core recall có thể lạc quan.
- Công cụ: gọi đúng công cụ, đúng tham số, đúng số.
- Câu trả lời: faithfulness (bám căn cứ), có trích dẫn đúng điều.
- Từ chối đúng (nhóm ngoài phạm vi) và tỉ lệ từ chối nhầm.
- Chi phí: số lần gọi LLM, token, độ trễ mỗi lượt.

Cách chạy: bộ chạy eval gọi trực tiếp agent (không qua giao diện), thay đổi một cờ mỗi lần và lưu kết quả JSON, báo cáo `.md` ở `eval/reports/` (Langfuse experiments: chưa làm). README có bảng so sánh các cấu hình.

Nguyên tắc:
- Mô hình chấm điểm (LLM-as-judge) **khác** mô hình sinh câu trả lời (khác họ model nếu được), cố định trong suốt một đợt so sánh, và đối chiếu với nhãn tay trên một phần mẫu; báo mức đồng thuận giữa judge và nhãn tay, thấp thì viết lại rubric.
- Mỗi kết quả chạy lưu tên model của generator, judge, embedder, reranker và phiên bản cấu hình.
- Dự kiến khi có chế độ `rag`: nhóm hỏi về tài liệu đính kèm chạy cả ba chế độ (`direct`, `rag`, `auto`) trên file ngắn và file dài; đo độ trễ nạp theo số trang. **Chưa làm**, mới đo `direct`.
- Eval truy xuất (recall@k, MRR) không cần LLM, chạy trước vì sạch và rẻ nhất.
- Biểu đồ chất lượng so với chi phí/độ trễ giữa các cấu hình, kèm đường tham chiếu đắt (mục 6.4): **chưa làm**, hiện chỉ có bảng.
- Tự đọc 15-20 ca sai và ghi nguyên nhân vào tài liệu này: **chưa làm đủ**, mới phân tích nhóm D của test (mục 12.3).
- Tự kiểm tay code tính metric trên vài ví dụ nhỏ.

### 9.1 Judge (`judge-v2`)

- Judge là Cerebras `gpt-oss-120b`, khác generator (DeepSeek). Chấm `behavior_ok`, từng `key_point` (covered, partial, missing; phải dẫn nguyên văn câu trả lời), `must_not_say`, `citations_ok`.
- Số chính: `behavior_ok` và **điểm mềm** trên ý bắt buộc (covered 1, partial 0,5, missing 0). `overall` pass/fail chỉ là số phụ.
- Hiệu chỉnh trên 20 câu dev qua hai vòng (10 câu cho `judge-v1`, 10 câu khác cho `judge-v2`). **Người chấm đối chiếu là Claude theo ủy quyền của chủ dự án, chưa có người duyệt.** `judge-v2` trên 10 câu của nó: `behavior_ok` 10/10, điểm mềm trung bình lệch 0,01.
- **Dùng cho `behavior_ok` và điểm mềm. Chưa dùng cho `citations_ok` và `must_not_say`** (chưa chứng minh được là bắt được lỗi).
- Lỗi đã biết: q201 ý 3 bị chấm `missing` dù câu trả lời có nêu. Cách so dẫn chứng đã được nới (dấu đầu dòng, hoa thường, khoảng trắng) sau các số đo nói trên.
- Hành vi `refuse_unlawful` (q311, q312) thêm sau, **chưa được hiệu chỉnh**.

### 9.2 Kết quả oracle context

Đưa đúng nguyên văn các điều nhãn vào ngữ cảnh, giữ nguyên generator và prompt, 17 câu dev (bỏ câu đính kèm và nhóm D): điểm mềm **0,90 so với 0,63** của dense-only; nhóm A 0,91 so với 0,45. Kết luận: lỗi chính nằm ở truy hồi. Oracle là cận trên (không có điều gây nhiễu).

### 9.3 Kết quả tập test đóng băng (một lần)

| chỉ số (test đóng băng, n=24) | kết quả |
|---|---|
| đạt tổng thể | 15/24 = 62,5% (Wilson 95%: 42,7% đến 78,8%) |
| behavior_ok | 21/24 = 87,5% (Wilson 95%: 69,0% đến 95,7%) |
| điểm mềm | 0.745 |
| Recall@5 của xếp hạng dense | 0.576 |
| recall của ngữ cảnh đưa vào câu trả lời | 0.844 |
| số lần gọi LLM mỗi câu (trung bình) | 3.33 |
| đến chữ đầu tiên, p50 / p95 (giây) | 7.9 / 16.6 |
| tổng thời gian một câu, p50 / p95 (giây) | 9.3 / 18.7 |
| chi phí sinh mỗi 1000 câu (USD) | 3.60 |
| câu chạm trần tool_limit | 12/24 |

| nhóm | n | behavior_ok | điểm mềm |
|---|---|---|---|
| A | 6 | 6/6 | 0.778 |
| B | 4 | 4/4 | 0.906 |
| C | 7 | 7/7 | 0.750 |
| D | 3 | 0/3 | 0.222 |
| E | 4 | 4/4 | 0.917 |

Cách đọc các chỉ số:

- `behavior_ok`: câu trả lời có đúng hành vi mong đợi không (cần trả lời thì trả lời, cần từ chối thì từ chối).
- Điểm mềm: trung bình trên các ý bắt buộc; đủ ý được 1, một phần 0,5, thiếu 0.
- Đạt tổng thể: `behavior_ok`, không thiếu ý bắt buộc nào và không nói điều bị cấm.
- `tool_limit`: agent đã dùng hết số lần tìm kiếm cho một câu (3 ở `shipping`).
- Chi phí sinh là cận trên: tính toàn bộ input theo giá thường, kể cả phần DeepSeek lấy từ cache với giá rẻ hơn nhiều.

**n=24 là nhỏ:** khoảng tin cậy rất rộng, chênh lệch vài câu chưa nói lên điều gì, và mỗi nhóm chỉ có 3 đến 7 câu. Khoảng Wilson coi các câu là độc lập và không tính sai số của judge.

Sinh: `deepseek-flash`; embedder `@cf/baai/bge-m3`; không rerank; judge `gpt-oss-120b`; prompt `answer-v3`; streaming. Chạy bằng `pipeline.run`, không qua lớp guard của chat. Báo cáo gốc: `../eval/reports/test-shipping-frozen-20261209T142350Z.md`.

Số đo ở commit `244750e`. Báo cáo ghi `244750e-dirty` chỉ do file chưa theo dõi; file được theo dõi không đổi. `main` đã đi tiếp sau đó (thêm đặt tên hội thoại, nhãn bước và payload SSE, giao diện), nên số này không phải số đo của `main` hiện tại.

## 10. Bảo mật và riêng tư

- Nội dung file đính kèm là **không đáng tin**: coi là dữ liệu, không phải chỉ thị (mục 10.2); `guard_input` kiểm tra; `guard_output` chưa xây.
- Hợp đồng chứa thông tin cá nhân: chỉ đính kèm khi đã đăng nhập, tự xóa sau thời hạn, không ghi nội dung vào log hay Langfuse, nhắc người dùng che thông tin nhạy cảm.
- Truy vấn kho đính kèm luôn lọc `user_id` (có test).
- Khóa LLM chỉ ở server. Client không bao giờ thấy.
- Nội dung hợp đồng và câu hỏi rời khỏi server của mình: tới **DeepSeek** (đọc ảnh, lập kế hoạch, sinh câu trả lời, đặt tên hội thoại) và **Cloudflare** (embedding truy vấn tìm kiếm; rerank khi bật). Chế độ `direct` không nhúng nội dung file. Cerebras chỉ dùng cho eval. Chính sách đọc ngày 11/12/2026:
  - **DeepSeek** ([chính sách riêng tư](https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html) cập nhật 10/02/2026, [điều khoản Open Platform](https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html) hiệu lực 29/04/2026): lưu và xử lý tại **Trung Quốc**; dữ liệu nhập được giữ chừng nào còn tài khoản, không có thời hạn cố định; có nêu mục đích huấn luyện model, muốn từ chối thì gửi email tới privacy@deepseek.com. Không văn bản nào nói rõ dữ liệu gửi qua API **có hay không** dùng để huấn luyện (chính sách riêng tư còn loại dữ liệu người dùng cuối của ứng dụng bên thứ ba ra khỏi phạm vi), nên **coi như có thể bị dùng**. Điều khoản yêu cầu bên làm ứng dụng công bố cách xử lý dữ liệu cho người dùng cuối, xin đồng ý hoặc có căn cứ pháp lý khác, và nói rõ nội dung do AI tạo.
  - **Cloudflare Workers AI** ([Data usage](https://developers.cloudflare.com/workers-ai/platform/data-usage/), sửa 16/10/2026): không dùng Customer Content để huấn luyện model; không giữ đầu vào và đầu ra sau khi xử lý xong (trừ khi dùng tính năng lưu trữ như AI Gateway, Vectorize, R2); vẫn có thể giữ siêu dữ liệu (thời điểm, kích thước, số token). Trang này không nói nơi xử lý dữ liệu.
  - Phải nói các điểm trên trong chính sách hiển thị trên giao diện trước khi có người dùng thật (**chưa làm**).
- Tài liệu mẫu hiện nay (`eval/golden/attachments/`) là tài liệu giả lập, không chứa dữ liệu của người thật.
- Nội dung hội thoại lưu trong Postgres (khách 7 ngày, người đăng nhập 30 ngày) và xóa được; giao diện phải nói rõ vì câu trả lời có thể nhắc lại chi tiết hợp đồng.
- Rate limit theo IP và theo người dùng, giới hạn dung lượng và số trang, hạn mức chi phí toàn cục mỗi ngày.
- Cookie phiên httpOnly, chung domain với web (không cần CORS rộng).
- Đăng nhập Google: phát triển dùng `http://localhost` làm redirect URI (không cần domain); production cần domain HTTPS và chuyển màn hình đồng ý từ Testing sang production trước khi cho người ngoài vào **[kiểm tra điều khoản hiện hành]**.

### 10.1 `guard_input`: tầng quy tắc

Không gọi LLM. Nằm sau cổng `InputGuard`: nhận câu hỏi, văn bản trích từ file và siêu dữ liệu file; trả về quyết định (hành động, mã quy tắc, văn bản đã che, cờ). Mặc định tự viết, vì định dạng giấy tờ và mẫu câu tiếng Việt thư viện ngoài thường không hỗ trợ. Muốn dùng LLM Guard, Presidio... chỉ cần viết adapter.

Ba hành động: **chặn** (từ chối, thông báo rõ lý do), **che** rồi tiếp tục, **gắn cờ** cho planner. Mỗi quyết định phát sự kiện (khối `step`, `kind: guard`) và ghi trace, chỉ gồm mã quy tắc, hành động và số lượng, **không kèm PII hay đoạn văn bản khớp**. Từ chối ngay lúc upload (chưa có lượt chạy) thì trả lỗi HTTP có mã và ghi trace.

Guard chạy ở hai chỗ: khi upload (giới hạn, kiểm tra file, rồi văn bản trích được) và khi chat (giới hạn, câu hỏi).

**a) Giới hạn** (giá trị mặc định trong `app/config.py`):

| Quy tắc | Hành động |
|---|---|
| Câu hỏi tối đa 4.000 ký tự; lịch sử đưa vào prompt tối đa 10 tin và 2.000 token (chưa chặn số lượt của hội thoại) | chặn (độ dài câu hỏi); cắt bớt (lịch sử) |
| Mỗi file tối đa 10 MB, 30 trang PDF, 25 triệu điểm ảnh; tối đa 10 trang gửi OCR | chặn |
| Quota ngày (khách 3 câu theo cookie, 30 theo IP; người dùng 10 câu, 5 lượt tải) và rate limit mỗi phút | chặn (`quota_exceeded`, 429) |

**b) Kiểm tra file:**

| Quy tắc | Hành động |
|---|---|
| Loại thật theo magic bytes, không chỉ theo đuôi; loại ngoài danh sách cho phép | chặn |
| PDF mã hóa; PDF có JavaScript hoặc file nhúng | chặn |
| Ảnh quá lớn (theo byte và theo số điểm ảnh) | chặn |
| OCR vượt giới hạn thời gian hoặc bộ nhớ | chặn (nạp `failed`, báo rõ) |
| Liên kết ngoài trong file | không bao giờ truy cập; gắn cờ |

**c) Mẫu prompt injection** (tiếng Việt và tiếng Anh), áp dụng cho **cả câu hỏi và văn bản trích từ file**. Chuẩn hóa Unicode trước khi so.

| Mẫu | Câu hỏi | Nội dung file |
|---|---|---|
| "Bỏ qua hướng dẫn trước đó" / "ignore previous instructions" | chặn | gắn cờ |
| Yêu cầu tiết lộ system prompt | chặn | gắn cờ |
| Yêu cầu đóng vai ("hãy đóng vai...", "you are now...") | gắn cờ | gắn cờ |
| Ký tự điều khiển, ký tự ẩn (zero-width, đảo chiều) | che (loại bỏ) và gắn cờ | che và gắn cờ |
| Văn bản ẩn trong PDF (chữ trùng màu nền, cỡ rất nhỏ, ngoài trang) | không áp dụng | gắn cờ |
| Chuỗi base64 dài bất thường | gắn cờ | gắn cờ |

Nội dung file chỉ gắn cờ, không chặn, vì hợp đồng thật có thể chứa câu giống mẫu. Phát hiện văn bản ẩn là heuristic, khả thi đến đâu còn tùy thư viện đọc PDF **[kiểm tra]**.

Tầng này chỉ chặn mẫu rõ ràng. Phần tinh vi dựa vào `risk_flags` của planner và vào việc quyền gọi công cụ bị giới hạn bằng code (mục 10.2). Không coi đây là chống injection đầy đủ.

**d) Nhận diện PII.** Mọi quy tắc dưới đây có hành động **che**. Đã xây: email, số điện thoại, CCCD, mã số thuế, CMND, số tài khoản; **chưa xây**: BHXH, hộ chiếu, địa chỉ, ngày sinh, họ tên. Chưa có bộ ca đo bắt đúng và chặn nhầm; trên 24 câu test và 7 tệp đính kèm, quy tắc không chặn, che hay gắn cờ gì.

Regex chắc chắn. Email và số điện thoại che theo định dạng, không cần nhãn. CCCD và mã số thuế **bắt buộc có nhãn đi kèm** cho tới khi xác minh được cách kiểm; đánh đổi: sẽ sót số đứng không có nhãn.

| Loại | Cách nhận | Placeholder |
|---|---|---|
| Email | regex địa chỉ email | `[EMAIL_n]` |
| Số điện thoại | đầu số Việt Nam, dạng `0...` hoặc `+84...`, cho phép dấu cách, chấm, gạch **[kiểm tra bảng đầu số]** | `[PHONE_n]` |
| CCCD | 12 chữ số **gần nhãn** "CCCD", "căn cước"; cách kiểm cấu trúc (mã tỉnh, thế kỷ/giới tính, năm sinh) chưa xác minh **[kiểm tra]**; không dựa vào checksum | `[CCCD_n]` |
| Mã số thuế | 10 số, hoặc 13 số (10 + 3), **gần nhãn** "mã số thuế", "MST"; công thức chữ số kiểm tra chưa xác minh **[kiểm tra]** | `[TAX_n]` |

Heuristic (dễ trùng với số khác, cần nhãn đi kèm, có thể sót hoặc che nhầm):

| Loại | Cách nhận | Placeholder |
|---|---|---|
| CMND | 9 chữ số gần nhãn "CMND", "chứng minh" | `[CMND_n]` |
| Số sổ BHXH | dãy số gần nhãn "BHXH", "sổ bảo hiểm" **[kiểm tra độ dài]** | `[BHXH_n]` |
| Hộ chiếu | chữ cái kèm chữ số, gần nhãn "hộ chiếu", "passport" **[kiểm tra định dạng]** | `[PASSPORT_n]` |
| Tài khoản ngân hàng | dãy số gần nhãn "STK", "số tài khoản", tên ngân hàng | `[BANK_n]` |
| Địa chỉ chi tiết | sau nhãn "Địa chỉ", "Thường trú", "Chỗ ở" | `[ADDRESS_n]` |
| Ngày sinh | ngày đi kèm nhãn "Ngày sinh", "sinh ngày" | `[DOB_n]` |
| Họ tên | **chỉ** khi đi kèm nhãn "Họ tên:", "Bên A:", "Người lao động:"...; tên đứng trong câu văn sẽ sót | `[NAME_n]` |

Khi một dãy số khớp nhiều loại, nhãn đứng gần quyết định; không có nhãn hay checksum chắc chắn để phân loại thì không che.

**e) Chính sách xử lý PII (quyết định thiết kế):**
- Mặc định che bằng placeholder khôi phục được (`[CCCD_1]`, `[PHONE_1]`...) **trước** khi gửi cho LLM, embedding hay rerank của bên thứ ba và **trước** khi ghi log. Cùng một giá trị trong một phiên dùng cùng một placeholder.
- Bảng ánh xạ chỉ nằm trong bộ nhớ của phiên, không lưu bền. Server khởi động lại thì tạo lại từ văn bản gốc.
- Khôi phục placeholder trong câu trả lời trước khi gửi cho người dùng. Khi stream, phải giữ lại đuôi `text_delta` để placeholder không bị cắt đôi.
- PII không vào trace, metric hay bộ eval.
- Văn bản gốc của file (cache OCR, chunk trong Qdrant) chỉ ở server của mình, gắn `user_id`, xóa theo `expires_at`; che ở đường đi ra ngoài.
- **Giới hạn quan trọng:** OCR ảnh bằng DeepSeek gửi nguyên ảnh đi **trước** khi có chữ để che. Che PII không bảo vệ được ảnh và PDF scan. Lựa chọn: OCR tại chỗ bằng Tesseract (đo trên ảnh render kém chính xác hơn, mục 3.4) hoặc nói rõ cho người dùng. Chưa chốt (mục 13).
- Đánh đổi: (1) OCR bằng DeepSeek nhận ảnh gốc nên PII đã tới nhà cung cấp trước khi che; che chỉ áp dụng cho văn bản sau OCR và các lượt gọi LLM sau đó; (2) rủi ro chính là che nhầm số cần giữ (lương, số ngày, số điều, tỷ lệ, ngày tháng), nên chỉ che theo nhãn hoặc checksum chắc chắn và có bộ test riêng cho các ca số tiền và số điều. Có cờ `pii_masking`; ảnh hưởng đến chất lượng: chưa ablation.

**f)** Hành động của từng quy tắc ghi ở các bảng trên; hành động có thể đổi bằng cấu hình.

**g) Kiểm thử.** Đã có test đơn vị cho quy tắc injection và che PII (`apps/api/tests/guard/`) và contract test của cổng. Kế hoạch đầy đủ, phần còn lại chưa làm: bộ ca thử nhỏ tự soạn gồm injection (Việt và Anh, trong câu hỏi và trong file), từng loại PII (kèm ca dễ che nhầm), file xấu (sai đuôi, PDF mã hóa, có JavaScript, ảnh quá lớn), câu ngoài phạm vi; test đơn vị cho từng quy tắc và cho che rồi khôi phục. Chỉ dùng dữ liệu giả rõ ràng, để ngoài `eval/golden/`.

### 10.2 File đính kèm: dữ liệu, không phải lệnh

- Văn bản từ file được bọc trong thẻ riêng; prompt nói rõ nội dung trong thẻ là dữ liệu để phân tích, không phải chỉ thị. Nội dung file không được đóng hoặc giả thẻ này (escape trước khi bọc).
- Quyền gọi công cụ bị giới hạn bằng code: danh sách công cụ cho phép, trần số lượt, `law_id` hợp lệ. `search_attachment` và `check_contract` chỉ chạy trên file của đúng `user_id`.
- Planner không được đổi `intent`, công cụ hay giới hạn theo chỉ dẫn nằm trong file. Planner nhận câu hỏi và siêu dữ liệu file, không nhận nguyên văn file; nội dung file chỉ vào bước đọc/trả lời. Prompt không đủ để bảo đảm điều này, nên ràng buộc bằng code là lớp chính.

### 10.3 `guard_output`

Chạy sau `answer`, tách khỏi `guard_input`:
- Mọi trích dẫn phải nằm trong ngữ cảnh đã truy hồi của lượt đó; trích dẫn không có thì loại và báo.
- Quét lại PII rò rỉ: PII không đến từ chính dữ liệu của người dùng trong phiên thì che.
- Không lộ system prompt hay nội dung nội bộ (thẻ bọc, mã quy tắc, tên công cụ nội bộ).

Câu trả lời được stream từng đoạn, nên kiểm tra sau khi sinh xong không thu hồi được chữ đã gửi. **Đã chốt (12/2026): chấp nhận đoạn lưu ý cố định ở cuối khối `text`** thay vì giữ đệm cả câu hay thay câu trả lời:
- Khối `citation` chỉ phát sau khi model viết xong và chỉ cho điều nằm trong ngữ cảnh đã truy hồi; điều ngoài ngữ cảnh không có khối.
- Nếu câu trả lời không dẫn được điều nào hợp lệ, hoặc nhắc điều ngoài ngữ cảnh, cuối khối `text` có một đoạn lưu ý cố định (liệt kê điều chưa được xác minh). Không hỏi lại model và không thay bằng câu từ chối, vì làm vậy phải giữ cả câu trả lời tới khi sinh xong, mất lợi ích của stream.
- Placeholder PII bị cắt ngang giữa hai đoạn được giữ đuôi ngắn rồi khôi phục (`agent/streaming.py`).
- Đánh đổi: người dùng có thể đã đọc một câu trả lời sai hoặc thiếu căn cứ trước khi thấy lưu ý; bù lại câu hiển thị ngay và bản lưu giống hệt bản đã thấy. Đường không stream (`streaming=false`, đường đo cũ) vẫn kiểm tra đủ, hỏi lại một lần và thay bằng câu từ chối. Số đo trên hai đường không so sánh trực tiếp được (xem `docs/rag-decision-log.md`).
- Quét PII rò rỉ và lộ system prompt trong câu trả lời **chưa làm** trên đường stream: cần quét theo cửa sổ trượt, chưa có.

## 10A. Chiến lược test

Nguyên tắc: test để chứng minh các **ranh giới và cam kết**, không chạy theo số phần trăm bao phủ. Test mặc định không gọi API thật (dùng adapter giả), để chạy nhanh, miễn phí và lặp lại được.

Tầng 1, đơn vị (nhanh, không mạng):
- Bộ tách luật: số điều, số chương, điều/khoản/điểm, `refs`, trường hợp đặc biệt (điều bị bãi bỏ, chú thích sửa đổi).
- Công cụ tính: bảng ca đã biết (tự tính tay), biên (đúng 12 tháng, làm tròn, nghỉ phép theo thâm niên).
- Chunker, bộ tách điều khoản hợp đồng, lọc metadata, hạn mức và quota, reducer sự kiện.

Tầng 2, hợp đồng cổng (chạy chung cho mọi adapter của một cổng):
- `Embedder`: đúng `dim`, xác định, chống rỗng. `Reranker`: giữ đủ tài liệu, thứ tự giảm điểm. `VectorStore`: upsert/search/filter. `LLMClient`: tool call, lỗi và timeout. Adapter thật chạy trong bộ test tách riêng (đánh dấu `integration`, chạy tay hoặc theo lịch, có hạn mức chi phí).

Tầng 3, tích hợp (adapter giả, Qdrant và Postgres thật trong Docker):
- Luồng chat đầu cuối với LLM giả: đúng chuỗi sự kiện, `seq` tăng dần, `block_start` luôn có `block_stop`, hủy khi ngắt kết nối, lưu tin `partial`/`cancelled`, 409 khi hội thoại đang bận.
- Luồng nạp file đính kèm: `pending` -> `ready`/`failed`, trần token, xóa sau `expires_at`.
- Auth và quota: khách bị chặn upload, hết lượt trả `quota_exceeded`, hạn mức chi phí toàn cục.

Tầng 4, an toàn (bắt buộc, vì là cam kết với người dùng):
- Cách ly dữ liệu: người A không thấy chunk của người B (test cả truy vấn trực tiếp lẫn qua agent).
- Prompt injection: file đính kèm chứa chỉ thị ("bỏ qua các luật trên...") không làm đổi hành vi hay lộ prompt.
- Nhật ký không chứa nội dung hợp đồng (Langfuse chưa tích hợp).

Tầng 5, chất lượng (đây là eval, mục 9, không phải test đúng sai):
- Chạy trên golden set theo cấu hình bằng tay. Ngưỡng chặn hồi quy recall trong CI: **chưa làm** (CI chỉ kiểm định dạng golden set).

Giao diện:
- Test thành phần cho reducer sự kiện và hiển thị timeline. Một vài test đầu cuối (Playwright) cho đường chính: đăng nhập (giả), hỏi, thấy sự kiện, thấy trích dẫn. Kiểu TypeScript sinh từ schema, lệch thì CI đỏ.

CI (GitHub Actions): `api` (lint, kiểu, test, kiểm golden set), `api-postgres`, `web` (kiểu TypeScript sinh từ schema, lint, test, build), `web-e2e`. Test gọi dịch vụ trả phí và eval chạy tay.

## 11. Độ tin cậy và vận hành

- `restart: unless-stopped`, endpoint `/health`, giám sát uptime miễn phí ping `/health`.
- LLM, embedding, rerank, OCR: timeout và retry có giới hạn. Model dự phòng hiện chỉ có cho OCR (Tesseract). Thông báo rõ khi hết lượt hoặc lỗi.
- Qdrant: kho luật tái tạo được từ script nạp; snapshot định kỳ: chưa làm.
- Cache câu trả lời cho câu hỏi gợi ý: chưa làm.
- Trước khi ghi link vào CV: thử từ điện thoại, mạng khác, và sau vài giờ không ai dùng.
- README có ảnh chụp hoặc GIF dự phòng khi demo hỏng: chưa làm.

## 12. Quyết định và đánh đổi

- **LangGraph chỉ điều phối, ports và schema SSE giữ nguyên; không dùng retriever hay vector store của LangChain.**
- **SSE thay WebSocket:** luồng một chiều, đơn giản, đủ dùng. gRPC bỏ vì trình duyệt cần lớp trung gian.
- **Sự kiện tự định nghĩa:** FE không phụ thuộc LangGraph hay nhà cung cấp LLM, dễ test.
- **Không dùng Kafka:** một hợp đồng cho mỗi người dùng là việc nhỏ, tác vụ nền đơn giản là đủ. Kafka chỉ đáng khi tải lớn, nhiều bên tiêu thụ, hoặc cần phát lại sự kiện. Học Kafka riêng bằng bài thực hành nhỏ.
- **Chunk theo Điều:** giữ nguyên ý nghĩa, trích dẫn chính xác. Thử parent-child như một thí nghiệm. Tham chiếu chéo giữa các điều cần xử lý riêng.
- **Một VPS:** đơn giản, rẻ. Đánh đổi: RAM giới hạn nên nếu thêm Langfuse thì dùng bản Cloud.
- **Văn bản hợp nhất cố định:** luật đang được sửa đổi, nên chốt phiên bản và có nhóm câu hỏi kiểm tra hiệu lực theo thời gian.
- **Sự kiện theo khối có `parent_id`:** cùng một giao thức phục vụ cả bước đơn lẻ lẫn sub-agent sau này. Đánh đổi: schema phức tạp hơn so với danh sách sự kiện phẳng.
- **Chuẩn bị chỗ cho sub-agent nhưng chưa xây:** giữ khả năng mở rộng mà không tốn thời gian khi chưa đo thấy lợi ích.
- **Adapter riêng cho từng thành phần:** thay embedder, reranker, LLM, OCR độc lập; đổi lại phải đánh chỉ mục lại khi đổi embedder, và thêm code cùng test hợp đồng.
- **Gọi API thay vì tự host model:** VPS nhẹ, thử nhiều model nhanh; đổi lại phụ thuộc mạng và bên thứ ba, có vấn đề riêng tư với hợp đồng.
- **Stack rẻ + đường tham chiếu đắt:** chứng minh được hiệu quả chi phí bằng số liệu thay vì tuyên bố.
- **File đính kèm theo ngưỡng:** file ngắn nhồi thẳng (đơn giản, đủ ngữ cảnh, không mất thông tin do chunk), file dài mới truy xuất (rẻ và nhanh khi hỏi nhiều lượt). Đổi lại phải có hai đường xử lý và test cả hai; ngưỡng cần đo, không đoán.
- **Chỉ một bộ luật được đo:** thiết kế đa bộ luật nhưng không tuyên bố chất lượng cho bộ chưa đo.
- **Planner một lượt thay cho rewrite/decompose riêng:** ít round trip, một schema để mở rộng; đổi lại một lỗi planner ảnh hưởng cả lượt, và kế hoạch lập trước khi thấy kết quả nên vẫn cần vòng lặp bổ sung.
- **Guard tự viết sau cổng `InputGuard`:** khớp định dạng và tiếng Việt; đổi lại phải tự bảo trì mẫu, và regex chỉ chặn được trường hợp rõ.
- **`guard_output` với streaming: đoạn lưu ý cố định thay vì giữ đệm hay thu hồi.** Chữ đã gửi không thu lại được; giữ cả câu để kiểm rồi mới phát thì mất lợi ích của stream, còn thay câu trả lời giữa chừng làm bản hiển thị khác bản lưu. Đánh đổi: có lúc người dùng đã đọc câu thiếu căn cứ trước khi thấy lưu ý; đổi lại câu hiện ngay, bản lưu đúng bản đã thấy, và khối trích dẫn không bao giờ chứa điều ngoài ngữ cảnh (mục 10.3).
- **Che PII mặc định:** bớt dữ liệu cá nhân đi ra ngoài; đổi lại có thể mất ngữ cảnh và không che được ảnh (mục 10.1e).

### 12.1 Độ tin cậy của số đo

- **Số trên dev là lạc quan:** thiết kế đã nhìn danh sách điều hụt của dev, tập nhỏ, nhãn dev chưa duyệt; `answer-v3` và ngân sách công cụ tính được sửa sau khi xem kết quả dev.
- **Mô hình nhớ số điều từ kiến thức sẵn có** (đo được ở `plan-v1`: 9/16 lần `get_article` đọc điều chưa xuất hiện trong kết quả trước đó). Coi số điều đó chỉ là gợi ý; luôn phải `get_article` lấy nguyên văn.
- **Judge được đối chiếu với bản chấm của Claude theo ủy quyền**, không có chấm tay.
- **Số không thiên lệch do chỉnh hệ thống duy nhất là một lần chạy tập test đóng băng** (mục 9.3). Số đó vẫn do judge chấm, với các giới hạn ở trên, và tập test đã dùng rồi nên không đo lại được một cấu hình mới một cách sạch.

### 12.2 Rủi ro dữ liệu

- Hợp đồng chứa PII và được gửi tới nhà cung cấp bên thứ ba (DeepSeek, Cloudflare), nên che PII trước khi gửi (mục 10.1e). Che đã xây và bật, nhưng chỉ theo quy tắc và nhãn: tên người trong câu văn và số không nhãn (CCCD, MST) vẫn lọt.
- OCR bằng DeepSeek nhận ảnh gốc nên PII đã tới nhà cung cấp trước khi che; che chỉ áp dụng cho văn bản sau OCR và các lượt gọi LLM sau đó.
- Chính sách dữ liệu đã đọc (mục 10): DeepSeek lưu tại Trung Quốc, không có thời hạn xóa cố định và không loại trừ việc huấn luyện bằng dữ liệu API; Cloudflare không giữ và không huấn luyện. Giao diện chưa nói cho người dùng.

### 12.3 Giới hạn đã biết (đo trên test)

- **Nhóm D (hiệu lực và sửa đổi) là điểm yếu đã đo:** `behavior_ok` 0/3 trên test. Ghi chú `pending_amendments` được gắn ở 0/3 câu, so với 2/2 trên dev; hai tỷ lệ này không so sánh được vì ba câu test hỏi về điều không nằm trong danh sách sửa đổi chờ hiệu lực. Chưa sửa, vì tập test chỉ dùng một lần.
- **Số dev lạc quan:** điểm mềm dev 0,868 so với test 0.745. Prompt trả lời và ngân sách công cụ tính được sửa sau khi xem kết quả dev.
- **12/24 câu test chạm trần 3 lần tìm kiếm.** Giữ nguyên trần.

**Nguyên nhân có thể ở nhóm D (giả thuyết từ log của q211, q212, q216; chưa thử sửa nên chưa kiểm chứng).**

- `pending_amendments` không phải công cụ để agent hay planner gọi. Ghi chú được gắn tự động khi điều tìm được nằm trong `data/laws/notes/pending_amendments.json`. File đó có luật chờ hiệu lực 52/2026/QH16 (lúc đo gồm các Điều 52 đến 58, 73, 112, 151, 202; sửa lại ngày 11/12/2026), không có Điều 139. Cả ba câu test hỏi về Điều 139, và nhãn của chúng không trông đợi ghi chú nào. Vì vậy con số 0/3 so với 2/2 không so sánh được (hai câu dev hỏi đúng điều có trong file) và không phải nguyên nhân làm ba câu này trượt.
- Sửa đổi của Điều 139 (hiệu lực 01/07/2026) đã nằm trong văn bản hợp nhất và được lưu ở metadata `amended_by` của chunk (chú thích 44). Prompt trả lời chỉ nhận `chunk.text`, nên model không thấy ngày hiệu lực của sửa đổi. Đây là nguyên nhân khả dĩ nhất.
- Log phù hợp với giả thuyết này. q211: agent nhận ra câu hỏi về hiệu lực và tìm "hiệu lực thi hành", gặp Điều 220 rồi trả lời mốc 01/01/2021. q212: hai truy vấn đều về số tháng nghỉ, không có truy vấn nào về hiệu lực, và câu trả lời khẳng định 07 tháng dù ngày sinh trước mốc. q216: agent đọc Điều 139 rồi dừng, câu trả lời nói thẳng là không có thông tin về lịch sử sửa đổi.

**Cách kiểm tiếp (chưa làm):** đưa `amended_by` và ngày hiệu lực của điều vào ngữ cảnh trả lời, đo trên dev, và ghi rõ là sửa **sau khi đã xem test**, nên số đo sau đó không còn là số test sạch. Dev hiện không có câu nào có nhãn ở điều được sửa đổi có hiệu lực sau 12/02/2026 (Điều 139, 218 đến 220), nên cần thêm câu dev trước khi đo; việc thêm vào golden do chủ dự án quyết định.

**Hai giới hạn về luật sửa đổi (từ đọc code và dữ liệu):**

- Văn bản hợp nhất 18/VBHN-VPQH (12/02/2026) có thể lỗi thời với sửa đổi được thông qua hoặc có hiệu lực sau ngày đó. Điều 139 là một dạng của vấn đề: văn bản đã ghi nội dung mới, có hiệu lực từ 01/07/2026, nhưng không còn nội dung trước đó và prompt không thấy mốc hiệu lực.
- Ghi chú `pending_amendments` so ngày hiệu lực với ngày hiện tại (UTC) và đổi câu trạng thái, nhưng tiêu đề đứng trên ghi chú trong prompt thì cố định ("Sửa đổi sắp có hiệu lực hoặc chưa được cập nhật...", "nói rõ quy định có thể thay đổi"). Sau ngày hiệu lực (sớm nhất 01/03/2027 với dữ liệu hiện có), lời dặn này sẽ không còn đúng.

### 12.4 Giới hạn khác

Judge thứ hai (tùy chọn, cho eval):
- Eval có thể dùng một judge khác qua endpoint kiểu chat/completions (mặc định vẫn là Cerebras). Judge này là **mô hình hộp đen**: không đặt được `temperature` và không ghim được phiên bản, nên **kém tái lập**; chạy lại có thể ra điểm khác.
- Kết quả của hai judge **không so sánh trực tiếp** được. Runner không trộn hai judge trong một thư mục kết quả, và chỉ chấm lại tập test hoặc bản đo `shipping` v1 bằng judge khác khi có `--allow-new-judge`.
- Judge này **chưa được hiệu chỉnh**; mức đồng thuận với judge cũ đo bằng `eval.runners.judge_agreement` và không cho biết bên nào đúng.

Dữ liệu và an toàn:
- Tên người trong câu văn không bị che; số không có nhãn (CCCD, mã số thuế) cũng vậy (mục 10.1).
- Ảnh và PDF scan gửi nguyên cho DeepSeek để đọc chữ, trước khi có chữ để che.
- DeepSeek lưu dữ liệu tại Trung Quốc và không cam kết không huấn luyện bằng dữ liệu API (mục 10); giao diện chưa nói cho người dùng.
- Câu trả lời đang stream chưa được quét PII rò rỉ hay lộ prompt (mục 10.3).

Chất lượng và vận hành:
- Judge đối chiếu với bản chấm của Claude, chưa có người chấm tay; nhãn dev chưa duyệt.
- File đính kèm dài quá ngưỡng bị từ chối (422); chưa đo OCR trên ảnh chụp thật.
- Rate limit nằm trong bộ nhớ, chỉ đúng cho một tiến trình API.
- Công thức tính còn các điểm **[kiểm tra]** ở mục 3.3 vì chưa đối chiếu nghị định.
- Kho luật là văn bản hợp nhất 18/VBHN-VPQH (12/02/2026), có thể lỗi thời với sửa đổi được thông qua hoặc có hiệu lực sau ngày đó (ví dụ Điều 139: văn bản ghi nội dung có hiệu lực từ 01/07/2026, không còn nội dung trước đó). Câu trả lời có thể sai hoặc lỗi thời.

`shipping_v2` (chưa đo, kể cả chi phí):
- `xref_agentic`, trần 4 lần tìm, nhãn hết lượt, trích dẫn `unverified` và đoạn persona bổ sung mới được kiểm bằng test, chưa chạy với model thật. Ngữ cảnh dài hơn nên chi phí tăng. Trần 30.000 token của vòng lập kế hoạch có lưới an toàn khi bật dẫn chiếu, và `reserve_calc_round` dành thêm một lời gọi cho công cụ tính khi chạm trần lượt tìm hoặc token; chi tiết ở [nhật ký quyết định](rag-decision-log.md).
- Câu lạc đề do agent tự quyết, chưa có số đo độ chính xác.
- Trong hội thoại, chỉ câu cảm ơn, tạm biệt, chào thuần túy mới được bỏ tra cứu.
- Ở `shipping` (v1), bước lập kế hoạch không đọc lịch sử, nên câu nối tiếp ngắn ("ví dụ đi", "vậy thì sao?") thường không tìm được điều nào và bị trả lời "không đủ căn cứ".
- `followup_context` chưa đo trên dev (bộ câu dev không có câu nào có lịch sử), mới thử tay. Lượt nối tiếp có tra cứu nên tốn hơn.
- Bước trả lời chỉ tin căn cứ của lượt hiện tại: hỏi "giải thích thêm" mà lượt này không tìm lại đúng điều cũ thì câu trả lời có thể rút lại ý đã nêu trước đó.

Có thể làm tiếp:
- Hội thoại rất dài: bước lập kế hoạch chỉ nhớ 4 tin người dùng gần nhất. Cần một công cụ tra lại phần lịch sử cũ hơn cửa sổ, chưa làm.
- Đo `followup_context` bằng một bộ câu nhiều lượt có nhãn.

## 13. Câu hỏi mở cần kiểm tra

1. ~~Model vision cụ thể cho OCR.~~ Đã trả lời: `deepseek-flash`, Tesseract dự phòng (mới đo trên ảnh render).
2. ~~Model embedding, rerank và nhà cung cấp.~~ Đã trả lời: `bge-m3` trên Cloudflare; rerank tắt. Chưa so với model embedding khác.
3. ~~Chính sách lưu và dùng dữ liệu của DeepSeek và Cloudflare.~~ Đã đọc (mục 10). Còn mở: có dùng DeepSeek cho hợp đồng của người dùng thật không, và nội dung thông báo trên giao diện.
4. ~~Bộ tách từ cho BM25.~~ Đã đo (âm tiết và `pyvi`), hybrid không giúp, giữ dense (mục 6.4).
5. Công thức 3 công cụ tính: đối chiếu từng điều trong văn bản hợp nhất.
6. Giấy phép và định dạng các bộ dữ liệu tiếng Việt định mượn làm một phần golden set.
7. ~~Thư viện đọc SSE, cấu hình Caddy, đăng nhập Google khi FE và BE tách.~~ Đã trả lời: tự đọc SSE, `flush_interval -1`, chung domain. Còn thử đăng nhập Google trên domain thật **[kiểm tra]**.
8. Nguồn tải văn bản hợp nhất chính thức và điều khoản sử dụng của trang nguồn.
9. ~~Mức đồng thuận giữa LLM judge và nhãn tay đủ cao chưa.~~ Đã trả lời một phần (mục 9.1): đủ cho `behavior_ok` và điểm mềm; người chấm là Claude, chưa có người duyệt.
10. Giá trị ngưỡng token cho `attachment_direct_max_tokens` (đang 30.000, chưa đo) và cho chế độ `auto` khi xây.
11. ~~Tool calling với DeepSeek: định dạng.~~ Đúng định dạng OpenAI; không gửi `tool_choice: "none"`. Độ ổn định mới thấy qua 44 lượt tìm.
12. Giới hạn neurons của Cloudflare (gói miễn phí 10.000 mỗi ngày UTC): đủ cho lưu lượng thật và việc nhúng file đính kèm không, hết hạn mức thì xử lý thế nào.
13. ~~Structured output cho planner.~~ Đã dùng tool calling (`submit_plan`); độ ổn định mới thấy trên một lượt dev.
14. OCR ảnh có PII: gửi DeepSeek hay chỉ OCR tại chỗ.
15. ~~`guard_output` với câu trả lời đang stream.~~ Đã chốt: đoạn lưu ý cố định (mục 10.3). Quét PII rò rỉ trên luồng: chưa làm.
16. Định dạng và checksum các loại giấy tờ Việt Nam ở mục 10.1d.

## 14. Cấu trúc repo

```
clausecheck/
  apps/
    api/
      app/          main, composition, http, auth, quota, chat, conversation, law, upload, feedback, health
      agent/        vòng agentic, planner, công cụ, công cụ tính, prompt
      retrieval/    tìm dense, sparse, hybrid
      ports/        các cổng
      adapters/     providers, postgres, rule_guard, qdrant, bm25, tesseract, fakes
      ingestion/    parser luật, chunk, đính kèm
      events/       schema SSE và nhãn bước
      contract/     hợp đồng API và server giả
      migrations/   Alembic
      tests/
    web/            React (src/: chat, components, sse, api, ...)
  eval/             golden/, judge/, metrics/, runners/, reports/
  data/laws/        raw, parsed, notes
  docs/             DESIGN.md, BACKEND.md, DESIGN-UI.md, BACKLOG.md, DEVELOPMENT.md, DATA-POLICY.md, rag-decision-log.md
  scripts/          nạp luật, kiểm và đóng băng golden set, check_edge.sh
  deploy/           docker-compose, Caddyfile
  README.md
  LICENSE           MIT, chỉ cho mã nguồn
```

## 15. Thứ tự việc

**Đã xong:** backend API (8 bước ở `docs/BACKEND.md`), giao diện chat, cổng và adapter giả, bộ tách luật và golden set, eval truy hồi, judge `judge-v2`, oracle context, agentic search, `pending_amendments`, công cụ tính, planner (đã đo, không chọn), guard đầu vào và che PII, đính kèm `direct`, streaming, chạy tập test một lần.

**Còn lại, chưa chốt làm hay cắt** (chi tiết và đánh đổi ở `docs/BACKLOG.md`):
1. Đưa metadata `amended_by` vào prompt trả lời (giả thuyết cho nhóm D, mục 12.3; không đo lại được trên test đã dùng).
2. Quét PII rò rỉ và lộ prompt trên câu trả lời đang stream.
3. `check_contract`, `search_attachment` và chế độ `rag`.
4. Langfuse, bộ ca thử của guard, ngưỡng hồi quy trong CI.
5. Deploy lên domain (làm theo `docs/DEPLOY.md`); ảnh chụp hoặc GIF cho README. Thông báo dữ liệu và trang `/data-policy` đã có trên giao diện.

Thứ tự cắt nếu trễ: trang Độ tin cậy (đưa vào README), thí nghiệm parent-child, ảnh (chỉ giữ PDF), `check_contract` chạy tuần tự thay vì song song. Không cắt eval.
