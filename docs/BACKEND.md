# Backend API: cấu trúc để dễ bảo trì và mở rộng

Trạng thái: **đã xây xong** cả 8 bước ở mục 6 (cập nhật 10/12/2026). Mục 1 đến 6 là thiết kế được duyệt ngày 09/12; các mục "Ghi chú cài đặt" phía sau mô tả code hiện tại. `DESIGN.md` vẫn là nguồn sự thật; tài liệu này chi tiết hóa mục 3.2, 5, 6.3 và 10 cho phần API, không gồm agent và retrieval.

## 1. Hiện trạng trước khi viết (đã xử lý)

Đã tốt, nên giữ:
- Cổng `Protocol`, adapter giả, contract test, một composition root.
- Sự kiện SSE là Pydantic union; `RunEmitter` bảo đảm đóng khối.
- `create_app(settings)` cho test truyền cấu hình riêng.

Các vấn đề phải xử lý trước khi mở cho người dùng (giữ lại làm lịch sử; đã sửa trong các bước ở mục 6):

| Vấn đề | Chỗ | Hậu quả |
|---|---|---|
| Một `UsageMeter` dùng chung cả tiến trình | `app/composition.py`, `adapters/providers/usage.py` | `max_run_usd` cộng dồn mọi request từ lúc khởi động, không phải mỗi lượt |
| `max_session_usd` lưu ra file, không tự reset | như trên | Chạm trần thì mọi request sau đều bị từ chối cho đến khi xóa file |
| `BudgetExceededError` bị bắt chung với `PortError` | `app/chat.py` | Client nhận `upstream_error`, `retryable=true`, rồi thử lại vô ích |
| Sổ chi phí không nằm trên volume trong Docker | `deploy/docker-compose.yml` | Tạo lại container là mất số đã tiêu |
| Postgres 18 đang mount `/var/lib/postgresql/data` | `deploy/docker-compose.yml` | **Đã xác nhận** bằng `docker compose up`: với volume mới, container `postgres:18.7-alpine` khởi động lại liên tục, unhealthy. Mount `/var/lib/postgresql` thì healthy và dữ liệu còn sau khi tạo lại container |
| `/health` luôn trả `ok` | `app/main.py` | Giám sát không phát hiện được lỗi phụ thuộc |
| `Container` chỉ có phần AI | `app/composition.py` | Thêm auth, quota, upload vào đây sẽ phình quá 300 dòng |

## 2. Cấu trúc: chia theo tính năng

```
apps/api/
  app/
    main.py            create_app, lifespan, gắn router
    composition/       ai.py, storage.py, services.py, container.py
    config/            nhóm theo chủ đề: providers, retrieval, auth, quota
    http/              errors.py, deps.py (current_subject), middleware.py
    auth/              router.py, service.py, subject.py, tokens.py (Google nằm ở adapters/providers/google.py)
    quota/             router.py (nếu cần), service.py, policy.py
    chat/              router.py, service.py (vòng đời lượt chạy), schemas.py
    conversation/      router.py, service.py, schemas.py, cleanup.py
    law/               router.py, service.py, schemas.py
    upload/            router.py, service.py, schemas.py, cleanup.py
    feedback/          router.py, service.py, schemas.py
    health/            router.py, checks.py
  ports/               thêm repository và IdentityProvider
  adapters/postgres/   models, repositories
  migrations/          Alembic
```

Lý do chia theo tính năng: sửa một tính năng thì chỉ mở một thư mục. Chia theo tầng (`routers/`, `services/`, `schemas/`) làm mỗi thay đổi rải ra ba nơi.

### Quy tắc phụ thuộc

```
router -> service -> ports <- adapters
```

- `router`: đọc request, gọi service, trả response. Không SQL, không quy tắc nghiệp vụ.
- `service`: quy tắc nghiệp vụ. Không import FastAPI hay SQLAlchemy.
- Module này dùng module kia qua service của nó, nhận qua constructor. Không đọc bảng của nhau.
- `auth` chỉ trả ra `Subject(id, kind=guest|user)`. Các module khác không biết cookie hay JWT.

`tests/test_layering.py` quét import để CI chặn vi phạm.

## 3. Cổng mới

| Cổng | Việc | Adapter |
|---|---|---|
| `UserRepository` | tìm hoặc tạo theo `google_sub` | Postgres, in-memory |
| `QuotaRepository` | tiêu một lượt, đọc số còn lại, cộng chi phí ngày | Postgres, in-memory |
| `RunLog` | ghi `runs` (không có nội dung) | Postgres, in-memory |
| `FeedbackRepository` | lưu 👍/👎 | Postgres, in-memory |
| `DocumentRepository` | trạng thái nạp, chủ sở hữu, `expires_at` | Postgres, in-memory |
| `IdentityProvider` | đổi `code` lấy danh tính | Google, giả |
| `ConversationRepository` | hội thoại, tin nhắn, khóa lượt chạy, xóa hết hạn | Postgres, in-memory |
| `InputGuard` | kiểm tra đầu vào, quy tắc ở `DESIGN.md` mục 10.1: chặn, che, gắn cờ; trả mã quy tắc và văn bản đã che | quy tắc, giả |

Mỗi cổng có contract test chung. Danh sách này đã có trong `DESIGN.md` mục 4.

## 4. Các điểm thiết kế chính

**Quota.** Tiêu lượt bằng một câu lệnh nguyên tử (upsert có điều kiện), không đọc rồi ghi, để hai request song song không vượt hạn. Trừ lượt trước khi chạy agent. Hoàn lượt khi lỗi hệ thống hoặc nhà cung cấp (gồm hết ngân sách toàn cục); không hoàn khi client hủy hoặc guard chặn, nên lượt bị guard chặn vẫn bị trừ. Khách bị giới hạn theo **cả cookie và IP**, chạm một trong hai là hết lượt; chỉ lưu IP dạng băm có khóa. Sau Caddy, uvicorn mặc định không tin header chuyển tiếp từ địa chỉ khác localhost, nên phải cấu hình `--forwarded-allow-ips` và thử thật, nếu không mọi khách chung một IP **[kiểm tra]**.

**Chi phí.** Tách hai thứ: trần mỗi lượt là một đối tượng tạo mới cho từng request; hạn mức toàn cục theo ngày nằm trong Postgres. Sổ file chỉ còn cho eval và script. API đã chuyển sang Postgres (bảng `daily_cost`): `UsageMeter` đếm trong bộ nhớ, mỗi lượt chạy cộng chi phí của nó vào bảng khi kết thúc (kể cả lượt lỗi hoặc bị hủy, vì tiền đã tiêu), và lúc khởi động nạp lại tổng của hôm nay, nên khởi động lại không né được trần. Tổng chi phí chỉ được cộng khi lượt kết thúc, nên khi nhiều lượt chạy song song tổng ngày có thể vượt trần một chút (tối đa khoảng trần mỗi lượt nhân số lượt đang chạy). Giả định một tiến trình API (xem mục rủi ro); nhiều tiến trình sẽ cần đọc lại bảng trước mỗi lượt.

**Vòng đời lượt chat.** `ChatService`: kiểm quota -> tạo `run_id` -> chạy pipeline -> ghi `RunLog` (kể cả khi lỗi hoặc client ngắt). Router chỉ bọc SSE.

**Lỗi.** Một chỗ ánh xạ lỗi miền sang HTTP hoặc sang sự kiện. Với `POST /api/chat`, lỗi **trước khi mở stream** chỉ gồm HTTP 401, 404, 409 (`conversation_busy`, `document_not_ready`), 422 và 429. Mọi lỗi còn lại phát trong stream bằng sự kiện `error` (`code`, `message` tiếng Việt, `retryable`), gồm `quota_exceeded`, `input_blocked`, `budget_exceeded` (`retryable=false`), `upstream_error`, `internal_error`. Endpoint khác dùng HTTP status (upload thêm 413, 415).

**Auth.** JWT HS256 trong cookie `HttpOnly`, `Secure`, `SameSite=Lax`; endpoint ghi kiểm thêm `Origin`: chỉ từ chối (403 `forbidden`, dành riêng cho việc này) khi header `Origin` có mặt và không nằm trong `allowed_origins` (cấu hình, gồm origin của Vite khi dev); không có `Origin` thì cho qua. OAuth kiểm `state` (lưu trong cookie ngắn hạn) và dùng PKCE nếu thư viện hỗ trợ **[kiểm tra khi chọn thư viện]**.

| Endpoint | Ai gọi được |
|---|---|
| `GET /api/auth/google/login`, `GET /api/auth/google/callback` | mọi người |
| `GET /api/me`, `POST /api/auth/logout` | mọi người |
| `POST /api/consent` | mọi người |
| `POST /api/chat` | khách và người dùng, theo quota, đã đồng ý thông báo dữ liệu |
| `POST /api/upload`, `GET /api/docs/{doc_id}` | người dùng, đúng chủ sở hữu; upload cần đã đồng ý |
| `GET /api/conversations`, `GET /api/conversations/{id}`, `PATCH /api/conversations/{id}` (đổi `title`, 1 đến 80 ký tự), `DELETE /api/conversations/{id}` | chủ sở hữu (khách hoặc người dùng); người khác nhận 404 |
| `GET /api/laws/{law_id}/articles/{n}` | mọi người; `law_id` hoặc điều không có thì 404 |
| `POST /api/feedback` | chủ của `run_id` |
| `GET /health` | mọi người; hiện Caddy chỉ chuyển `/api/*` nên cần thêm route nếu giám sát từ ngoài |

**Đồng ý về dữ liệu.** Văn bản và phiên bản thông báo nằm ở `contract/notice.py`, đổi cùng nhau (có test). `GET /api/me` trả `consent {notice, accepted}`; `POST /api/consent {notice_version}` ghi nhận (204), phiên bản cũ thì 409. `POST /api/chat` và `POST /api/upload` của người chưa đồng ý bản hiện hành nhận 403 `consent_required`, trước khi trừ quota. Cổng `ConsentRepository`, bảng `consents` (migration 0010) khóa theo `(subject_id, notice_version)`. Đăng nhập đổi `Subject`, nên tài khoản được hỏi lại. Liên kết chính sách lấy từ `data_policy_url`.

**Hội thoại.**
- Không có `conversation_id` thì server tạo mới và trả id trong `run_start`.
- Chủ sở hữu là `Subject`. Id không tồn tại và id của người khác đều trả 404.
- Một lượt chạy mỗi hội thoại: chiếm `active_run_id` bằng một câu `UPDATE ... WHERE active_run_id IS NULL`; không chiếm được thì 409 `conversation_busy`. Lúc khởi động xóa các khóa cũ.
- Lưu tin người dùng khi bắt đầu, tin trả lời khi kết thúc: `complete`; `cancelled` khi client ngắt; `partial` khi lỗi sau khi đã có chữ; `error` khi lỗi trước khi có chữ. Lượt bị từ chối trước khi chạy agent (hết lượt, guard chặn) không lưu. Tin trả lời kèm `citations` là tham chiếu `{law_id, article_no, clause_no}`, không lưu nguyên văn, và `article_ids` là số các điều đã tìm được (migration 0008). Hủy mà chưa có chữ vẫn lưu tin rỗng `cancelled`. Việc ghi và nhả khóa phải chạy xong cả khi task bị hủy.
- Đồ thị LangGraph biên dịch **không có checkpointer**. Bảng `messages` là nguồn duy nhất: `ChatService` nạp N tin gần nhất trong ngân sách token (cả hai lấy từ cấu hình) rồi truyền vào pipeline.
- Task định kỳ xóa hội thoại không hoạt động quá 7 ngày (khách) hoặc 30 ngày (người đăng nhập), tính từ hoạt động cuối; hai giá trị lấy từ cấu hình. `DELETE` xóa hội thoại và tin nhắn ngay; `runs` giữ lại vì không có nội dung.

**Trích dẫn (`law/`).** Đọc từ dữ liệu luật đã parse, không gọi LLM hay Qdrant.

**Guard.** `ChatService` gọi `InputGuard` trước khi chạy agent; `upload` service gọi khi nhận file (giới hạn, kiểm tra file) và sau bước chép chữ. Quy tắc, hành động và chính sách PII theo `DESIGN.md` mục 10.1, không định nghĩa lại ở đây. `messages` lưu văn bản gốc; che chỉ áp dụng trên đường gửi tới nhà cung cấp, bảng ánh xạ nằm trong bộ nhớ và tạo lại được từ lịch sử.

**Request và log (`http/middleware.py`).** Mỗi request có `request_id` (server tạo, trả ở header `X-Request-ID`). Log JSON: `request_id`, `run_id`, method, mẫu route, status, thời gian, băm của subject. Không ghi body, query string, header, cookie hay thông điệp lỗi có thể trích nội dung.

**Tên hội thoại.** Hội thoại mới có `title` tạm ngay lúc tạo: 40 ký tự đầu của câu hỏi đã che PII, cắt theo từ, thêm `…` nếu cắt. Khi cờ `auto_title` bật (profile `shipping`; runner đo của `eval` đặt tắt), một tác vụ nền gọi một lần model sinh (`reasoning_effort` "none", tối đa 24 token, timeout 4 giây) chỉ với câu hỏi đầu đã che PII, rồi thay `title` và phát sự kiện `title` (`conversation_id`, `title`) nếu luồng còn mở; luồng đã đóng thì client đọc từ danh sách. Lỗi, quá giờ hoặc trả rỗng thì giữ tên tạm. Sau `PATCH` của chủ, `title_locked` đặt true và tên máy không ghi đè nữa. Lần gọi ghi vào `runs` với `label="title"` và vào chi phí ngày, không trừ lượt hỏi, và chịu trần chi phí như mọi lần gọi khác. Không log câu hỏi hay tên.

**Mất kết nối.** Không dùng `Last-Event-ID`; client gọi `GET /api/conversations/{id}` để lấy tin đã lưu.

**Upload.** Router nhận file và trả `doc_id`; việc nạp chạy nền trong tiến trình. Khi khởi động lại, đổi các `pending` cũ thành `failed`. Dọn file hết hạn bằng một task định kỳ trong `lifespan`. Chỉ chuyển sang hàng đợi (arq) khi cần hơn một tiến trình API.

**Health.** Tách `/health` (tiến trình sống) và `/health/ready` (Qdrant, Postgres, có timeout). Không gọi LLM mỗi lần ping vì tốn tiền; dùng trạng thái lần gọi gần nhất.

**Dữ liệu.** Đề xuất SQLAlchemy 2 async, `asyncpg`, Alembic **[kiểm tra phiên bản khi thêm]**. Các bảng ở `DESIGN.md` mục 6.3.

## 5. Mở rộng về sau

| Muốn thêm | Cách làm |
|---|---|
| Tính năng mới | Thêm thư mục trong `app/`, một router, một dòng ở composition |
| Cách đăng nhập khác | Adapter `IdentityProvider` mới |
| Bộ luật khác | `law_id` trong request, kiểm theo danh sách trong cấu hình |
| Nhiều tiến trình API | Đưa tác vụ nạp sang hàng đợi, rate limit ra ngoài tiến trình; xem lại việc xóa khóa lúc khởi động |

Chưa làm: microservice, event bus, framework DI, CQRS, repository tổng quát. Một người, một VPS thì chưa cần.

## 6. Thứ tự làm (mỗi bước một PR)

1. Sửa lỗi ở mục 1: trần chi phí, mã lỗi, hai volume trong compose.
2. Hợp đồng OpenAPI, kiểu TypeScript sinh ra, server giả cho auth, `/api/me`, upload, docs, feedback, conversations, laws (gồm `conversation_id` của chat và các mã lỗi).
3. Postgres, Alembic, `RunLog`; tách `composition/` và `chat/`; `http/` (lỗi, `request_id`, log), gồm ánh xạ lỗi sang HTTP status cho lỗi trước khi mở stream (401, 404, 409, 422, 429); `quota_exceeded` và `input_blocked` phát trong stream.
4. `auth`.
5. Quota và rate limit.
6. `conversation`.
7. `upload` và chế độ `direct`.
8. `feedback`, `health/ready`.

Endpoint `law/` làm thật ở bước 3; `InputGuard` cho chat ở bước 6, cho upload ở bước 7.

## Ghi chú cài đặt auth

- Google qua Authlib (code flow + PKCE S256, `state` và `nonce`); id_token kiểm bằng `joserfc` (RS256, `iss`, `aud`, `exp`, `nonce`). `authlib.jose` đã deprecated nên không dùng. Adapter Google dùng `httpx2` (do Pydantic duy trì, có sẵn trong cây phụ thuộc qua langsmith/langgraph, ràng buộc `>=2,<3` trùng langsmith); Authlib tự dùng `httpx2` nếu có, và không yêu cầu nó.
- Ba loại JWT HS256 trong cookie HttpOnly, SameSite=Lax, Secure (tắt được cho dev): `session` (1 ngày, mang tên và email, bảng `users` không lưu dữ liệu cá nhân), `guest` (30 ngày), `oauth_flow` (10 phút, chỉ gửi tới `/api/auth/google`).
- Callback lỗi (state sai, Google từ chối) chuyển về trang chủ với `?login_error=state|provider`, vì đây là điều hướng của trình duyệt.
- 403 `forbidden` chỉ dành cho kiểm Origin ở `/api/*` với phương thức ghi.
- JWT là stateless nên đăng xuất chỉ xóa cookie `session`; token đã phát vẫn hợp lệ tới khi hết hạn nếu ai đó giữ bản sao. Vì vậy `session` chỉ sống 1 ngày.
- Dev: đặt `CLAUSECHECK_COOKIE_SECURE=false` nếu trình duyệt không nhận cookie Secure trên `http://localhost` (Safari).

## Ghi chú cài đặt quota và rate limit

- `POST /api/chat` nhận `Subject` từ `auth`. Thứ tự sự kiện đúng hợp đồng: `run_start`, `quota_update` (còn lại sau khi trừ), rồi phần còn lại; hết lượt thì `run_start` rồi `error quota_exceeded` (`retryable=false`), không chạy gì, `RunLog` ghi trạng thái `quota_exceeded`.
- Hoàn lượt (kèm một `quota_update` trước `error`) khi `upstream_error`, `internal_error` hoặc `budget_exceeded`. Không hoàn khi client hủy. Lượt bị guard chặn vẫn bị trừ.
- Hạn mức mỗi ngày, cấu hình được: khách theo cookie `guest_cookie_daily_limit` (3) và theo địa chỉ `guest_ip_daily_limit` (30, vì địa chỉ có thể dùng chung), không tải lên; người dùng `user_daily_questions` (10) câu và `user_daily_uploads` (5) lượt tải lên, không bị chặn theo IP. Khách hết lượt nhận thông báo gợi ý đăng nhập để có số câu của người dùng. **Ngày quota reset theo UTC** (00:00 UTC là 07:00 giờ Việt Nam). Khách bị đếm theo cả cookie `guest` lẫn địa chỉ (chỉ lưu `HMAC-SHA256` có khóa của địa chỉ, khóa suy ra từ `JWT_SECRET`); chạm một trong hai là hết lượt, và lượt đã trừ ở khóa kia được trả lại. `QuotaService.consume(..., "uploads")` đã sẵn cho `upload` (bước 7); khách luôn bị từ chối.
- Rate limit trong bộ nhớ, cửa sổ cố định 1 phút: `/api/auth/*` theo IP (20); `POST /api/chat` theo IP (30) và theo từng cookie `session`/`guest` (10). Quá giới hạn trả HTTP 429 `rate_limited` kèm `Retry-After` (số giây còn lại của cửa sổ); header này có trong hợp đồng cho mọi 429. Bảng đếm được dọn khi vượt 10.000 khóa. Một tiến trình API; nhiều tiến trình cần chuyển ra ngoài (xem mục rủi ro).
- Địa chỉ IP do `ClientAddressMiddleware` (`app/http/client_address.py`) đặt, thay cho xử lý header của uvicorn (Compose chạy uvicorn với `--no-proxy-headers`, vì uvicorn ghi đè địa chỉ kết nối nên không còn biết kết nối đến từ đâu). Chỉ khi kết nối đến từ `CLAUSECHECK_TRUSTED_NETWORKS` (Compose đặt bằng mạng `edge`, `EDGE_SUBNET`, mặc định `172.30.0.0/24`, chỉ có Caddy và API) thì header mới được tin; API không mở cổng nào ra ngoài. Header là `X-Forwarded-For` (lấy từ phải sang, bỏ qua các proxy của mình, như uvicorn), và với `CLAUSECHECK_TRUSTED_PROXY=cloudflare` thì `CF-Connecting-IP` được ưu tiên. Cờ mặc định tắt. Mọi nơi dùng địa chỉ (hạn mức khách theo IP, rate limit, kể cả upload) đọc `scope["client"]` sau middleware này. Đã thử qua Caddy thật ở PR này (xem docs/DEPLOY.md, mục kiểm tra).

## Ghi chú cài đặt hội thoại

- Lưu thật: tin của người dùng lưu ngay khi lượt được nhận (sau khi qua quota); tin của trợ lý lưu khi lượt kết thúc, kể cả lỗi hoặc bị hủy. `status`: `complete`; `cancelled` (client hủy); `partial` (lỗi sau khi đã có chữ); `error` (lỗi trước khi có chữ, nội dung rỗng). Chữ và trích dẫn lấy từ chính các sự kiện đã phát (`TranscriptSink`), nên bản lưu giống hệt bản người dùng đã thấy. Trích dẫn chỉ là tham chiếu `law_id`, `article_no`, `clause_no`.
- Hết lượt hoặc bị guard chặn thì không lưu gì: hội thoại mới không được tạo (`run_start.conversation_id` là `null`), hội thoại cũ giữ nguyên và khóa được nhả.
- Chặn trước khi mở stream (HTTP): `conversation_id` của người khác hoặc không có thì 404; hội thoại đang có lượt chạy thì 409 `conversation_busy` (cả khi gửi tiếp lẫn khi xóa). Khóa là `active_run_id`, lấy bằng một câu lệnh nguyên tử; khởi động API thì nhả hết khóa (lượt đang chạy của tiến trình cũ không bao giờ kết thúc). Khóa có hạn (`locked_until` = hạn chót lượt chạy `run_max_seconds` 240 giây cộng đệm `conversation_lock_buffer_s` 30 giây): khóa tự hết hạn nên client ngắt giữa chừng không làm kẹt hội thoại, và một lượt chạy quá `run_max_seconds` bị dừng (`upstream_error`, thử lại được) trước khi khóa hết hạn. Người nhả khóa phải đúng `run_id` đang giữ, nên lượt cũ tỉnh dậy không nhả nhầm khóa của lượt mới.
- Lịch sử: chỉ những lượt đã trả lời `complete` (cả câu hỏi và câu trả lời), lấy từ mới tới cũ, giữ nguyên cả lượt, tối đa `history_max_messages` tin (10) và `history_token_budget` token (2000). Số token là ước lượng theo ký tự (`history_chars_per_token`, 3,0), chưa đo với tokenizer thật. Lịch sử chỉ vào câu lệnh tạo câu trả lời, **chưa** vào bước tìm điều luật: câu hỏi nối tiếp kiểu "thế còn thử việc thì sao" vẫn được tìm bằng nguyên văn câu đó. Cần viết lại câu hỏi theo ngữ cảnh nếu đo thấy kém.
- Hết hạn: khách 7 ngày, người đăng nhập 30 ngày, tính từ hoạt động cuối (mỗi tin mới dời hạn). Một tác vụ trong lifespan xóa mỗi `conversation_cleanup_interval_s` (1 giờ) và lỗi của một vòng không làm dừng tác vụ.
- Không log nội dung: log chỉ có mã lượt, tên loại lỗi; có test kiểm câu hỏi không xuất hiện trong log.

## Ghi chú cài đặt feedback

- `POST /api/feedback` (204): `run_id`, `value` (`up`|`down`), `note` (tùy chọn, tối đa 500 ký tự; đã thêm vào hợp đồng). Chỉ người sở hữu `run_id` (khách theo cookie hoặc người dùng) đánh giá được; lượt của người khác hoặc không tồn tại đều là 404. Quyền sở hữu đọc từ `RunLog` (`subject_id` của lượt), không từ yêu cầu.
- Mỗi lượt một đánh giá; gửi lại thì thay thế (kể cả ghi chú). Lưu `subject_id`, nhãn, ghi chú, thời điểm (migration 0004). Ghi chú không vào log.
- `RunLog` ghi một dòng `running` (có `subject_id`) ngay khi lượt bắt đầu, trước sự kiện đầu tiên, rồi thay bằng kết quả khi kết thúc; nên `run_id` client thấy luôn tồn tại và đánh giá không bị 404 sớm. Ghi dòng đầu lỗi thì chỉ log, lượt vẫn chạy.

## Ghi chú cài đặt compose và lối vào

- Một lệnh chạy cả stack được viết ở `README.md`. Compose đọc `SITE_ADDRESS` và `EDGE_SUBNET` từ shell hoặc `--env-file .env`; Caddy không nhận các biến còn lại của `.env` (mật khẩu Postgres, khóa nhà cung cấp).
- Caddy: `/api/*` đi qua `reverse_proxy` với `flush_interval -1` và không dùng `encode`, nên luồng SSE không bị đệm hay nén; `encode` chỉ áp cho file tĩnh. `/health` đi thẳng tới API. Caddy mặc định thay `X-Forwarded-For` do client gửi bằng địa chỉ nó thấy.
- `scripts/check_edge.sh` kiểm ba điều trên stack thật (xem README): health và trang web qua Caddy, `X-Forwarded-For` giả không đổi địa chỉ API thấy, SSE ra từng sự kiện và không nén. Phần SSE dùng server giả của hợp đồng thay cho API (có thể làm chậm bằng câu hỏi `mock:long`), nên `python-multipart` là phụ thuộc chạy thật (upload cũng cần nó), và server giả đọc điều luật từ `articles_file` trong cấu hình.
- Dịch vụ `index` (profile `index`) nạp điều luật vào Qdrant theo yêu cầu; không tự chạy vì với embedder thật nó tốn tiền.

## Ghi chú cài đặt health

- `GET /health`: tiến trình còn sống, không kiểm gì. `GET /health/ready`: hỏi song song từng phụ thuộc, mỗi cái trong `ready_timeout_s` (2 giây): Postgres (`SELECT 1`) và Qdrant (liệt kê collection); với lưu trữ trong bộ nhớ thì không có gì để hỏi. **Không bao giờ gọi LLM hay dịch vụ trả phí.** 200 khi tất cả `ok`; ngược lại 503 cùng thân `{status: "unavailable", checks: {...}}` với từng mục `ok`, `failed` hoặc `timeout`. Lỗi gốc chỉ vào log (tên loại), không vào phản hồi. Hợp đồng và server giả có cả hai đường dẫn.

## Ghi chú cài đặt lỗi Qdrant và CI

- Adapter Qdrant bọc lỗi thư viện thành `VectorStoreError` (một `PortError`): không kết nối được, hết thời gian, thiếu collection (`IndexMissingError`, không thử lại được) và lỗi khác. Chuỗi lỗi cố định theo mã bằng tiếng Việt, không chứa địa chỉ hay nội dung phản hồi của Qdrant; log chỉ ghi loại lỗi hoặc mã HTTP. Lượt chat gặp các lỗi này kết thúc bằng `upstream_error`, `retryable` lấy từ lỗi (thiếu chỉ mục: false).
- CI có job `api-postgres`: Postgres thật (service container, database `clausecheck_test`), chạy migration trên database rỗng, `alembic check`, rồi các test `integration` chỉ cần Postgres. Các test này xóa bảng nên từ chối chạy nếu thiếu `ALLOW_DB_WIPE=1` hoặc tên database không chứa `test`. Test Qdrant thật và test gọi dịch vụ trả phí không chạy trong CI. `tests/test_migrations.py` khẳng định chỉ có một head.

## Ghi chú cài đặt guard và che PII

- Cổng `ports/input_guard.py`: `check(text, source, session)` trả `GuardDecision(action, masked_text, flags)`; `mask(text, session)` chỉ che (dùng cho lịch sử). `flags` chỉ gồm mã quy tắc và số lượng, không bao giờ có đoạn khớp. `PlaceholderMap` là bảng ánh xạ của một phiên, nằm trong bộ nhớ.
- Trong `POST /api/chat` (cờ `input_guard` hoặc `pii_masking`): sau khi trừ lượt, `Screener` che lịch sử theo thứ tự rồi kiểm câu hỏi. Chặn: `run_start` (không có hội thoại mới), `quota_update`, khối `step guard` ("câu hỏi bị chặn"), `error input_blocked`; không lưu gì, nhả khóa, vẫn bị trừ lượt, `RunLog` ghi `input_blocked`. Không chặn: khối `step guard` ngay sau `quota_update` (nói số mục đã che hoặc "không có vấn đề"), rồi chạy agent với câu hỏi và lịch sử đã che.
- `messages` lưu văn bản gốc. Placeholder được khôi phục trong văn bản câu trả lời trước khi phát, nên bản lưu giống bản người dùng thấy. Câu trả lời được phát từng đoạn (xem mục phát từng đoạn bên dưới); phần đuôi có thể là đầu của một placeholder được giữ lại và khôi phục (`agent/streaming.py`).
- Mã số đánh theo thứ tự xuất hiện trong lịch sử đang nạp. Lịch sử chỉ gồm các lượt `complete` trong ngân sách token, nên số có thể đổi giữa hai lượt khi lịch sử bị cắt; trong một lượt thì nhất quán.
- Mặc định (PR 3b): `input_guard` và `pii_masking` **bật**; tắt bằng biến môi trường nếu cần. Số điện thoại: một số 10 chữ số bắt đầu 03/05/07/08/09 không bị che khi liền trước có "số hợp đồng", "số HĐ", "mã số", "Điều" hoặc liền sau là "đồng", "VND", "%", "ngày", "giờ", "tháng", "năm"; nhãn điện thoại (SĐT, liên hệ, hotline, zalo, tel) thắng các quy tắc đó. Chữ Cyrillic và Hy Lạp giống chữ Latin được quy về chữ Latin khi so khớp. Log: pdfminer bị ghim ở WARNING vì nó ghi chữ của file ở DEBUG; có test `caplog` cho đường chat và đường file.
- Giới hạn đã biết: một số 10 chữ số kiểu điện thoại đứng một mình, không nhãn và không đơn vị, vẫn bị che. Đầu số lấy từ trí nhớ **[kiểm tra]**. Số đứng không nhãn (CCCD, MST) không bị che. Chưa làm: giới hạn số lượt hội thoại, CMND/BHXH/hộ chiếu/địa chỉ/ngày sinh/họ tên (heuristic), Guard cho chữ của file chạy lúc chat (mục upload); planner nhận cờ của guard.

## Ghi chú cài đặt upload (chế độ direct)

- `POST /api/upload` (202): chỉ người dùng đăng nhập (khách 401). Kiểm theo thứ tự: dung lượng và loại thật theo magic bytes, PDF có `/Encrypt`, `/JavaScript`, `/JS`, `/EmbeddedFile`, `/Launch` (quét byte thô, bỏ sót tên nằm trong object stream), số trang, số điểm ảnh; hỏng loại thì 415 `unsupported_file`, quá lớn thì 413 `payload_too_large`. File bị từ chối không tốn lượt; sau đó mới trừ lượt `uploads` (hết thì 429 `quota_exceeded` kèm `Retry-After` tới 00:00 UTC) và hoàn lượt nếu không lưu được file.
- Nạp nền trong tiến trình: PDF lấy chữ trực tiếp, trang dưới `attachment_min_text_chars` ký tự được vẽ ra ảnh và qua cổng `VisionOCR` (song song có giới hạn), ảnh qua OCR. Trạng thái `pending` -> `ready` | `failed` (`ocr_failed`, `internal_error`); `pages_done` cập nhật theo trang. Cache theo `(user_id, sha256)`, xóa cùng tài liệu. Khởi động lại thì `pending` cũ thành `failed`.
- File gốc và chữ ở `FileStore` (`file_store=local` trong compose, volume `attachment_files`); `expires_at` sau `attachment_ttl_hours` (24), tác vụ dọn xóa bản ghi và file.
- Chat: `document_ids` kiểm trước khi mở stream: không phải của mình hoặc không có thì 404, chưa `ready` thì 409 `document_not_ready`, tổng token quá `attachment_direct_max_tokens` thì 422 `attachments_too_large` (thông báo tiếng Việt cố định nằm ở `ATTACHMENTS_TOO_LARGE_MESSAGE`; thân lỗi theo hợp đồng chỉ có `code`). Chữ của file được che bằng cùng `PlaceholderMap` của câu hỏi, đi vào vùng `<tai_lieu>` kèm lời nhắc là dữ liệu không đáng tin, ký tự `<` `>` được escape. Planner không nhận chữ của file.
- Chi phí OCR: tác vụ nạp nền chạy trong phạm vi đo riêng (`run_scope`), xong thì cộng vào `daily_cost` cả khi lỗi; trần ngày (`max_daily_usd`) tính chung chat và OCR vì cùng một `UsageMeter`. `attachment_ocr_max_pages` (10) giới hạn số trang gửi OCR mỗi tài liệu, quá thì `failed` (`ocr_failed`) trước khi trả tiền. Trang có lớp chữ không tính.
- Guard cho chữ của file chạy lúc chat (nơi chữ rời server), không lúc nạp: chỉ gắn cờ, chưa chuyển cờ cho planner.
- Migration 0006 thêm `documents.filename` và `documents.pages_done`.
- **Tệp đính kèm của tin nhắn** (migration 0011). Tin của người dùng trả thêm `attachments: [{id, name, kind, size_bytes, status}]`, rỗng nếu không có; tin của trợ lý luôn rỗng. `kind` là `image` hoặc `pdf`; `status` là `available` hoặc `expired`. Không trả nội dung, chữ trích, key object hay URL.
  - Dữ liệu là **bản sao theo tin** (`messages.attachments`, JSONB), chụp lúc gửi câu hỏi, vì dòng `documents` bị xóa khi hết hạn (24 giờ) còn tin sống 7 hoặc 30 ngày. Mỗi phần tử giữ `doc_id`, tên, loại, dung lượng và `expires_at`.
  - `status = expired` khi `expires_at` đã qua (không cần đợi job dọn); file đã bị job dọn xóa thì chắc chắn đã quá hạn.
  - `name` là tên người dùng đặt, làm sạch khi lưu (`ingestion/attachments/names.py`): bỏ ký tự điều khiển, cắt 120 ký tự, rỗng thì thành `file`. `name`, `kind`, `size_bytes` có thể là `null` với tài liệu tạo trước migration (`documents.kind` và `documents.size_bytes` nullable, bản ghi cũ để null); không đoán.
  - Chỉ chủ hội thoại đọc được: đi qua `GET /api/conversations/{id}` vốn lọc theo chủ, người khác nhận 404. Tên file có thể chứa tên người và được giữ cùng hội thoại (7 hoặc 30 ngày), lâu hơn file (24 giờ).

### Test hợp đồng cho server thật

`tests/test_real_server_contract.py` chạy `create_app` với adapter giả và so với `openapi.json` đã commit: mọi route của hợp đồng có ở server thật; mã trạng thái của từng phản hồi nằm trong danh sách khai báo; thân khớp model của hợp đồng (`Me`, `Document`, `Conversation`, `Article`, `ErrorBody`, ...); luồng SSE đúng thứ tự (`run_start` đầu, `run_stop` cuối, số `seq` liên tục, mỗi `block_start` có `block_stop`); các mã lỗi 401, 403, 404, 409, 413, 415, 422 (`invalid_request`, `attachments_too_large`), 429 kèm `Retry-After`. Bài test này tìm ra hai chỗ lệch đã sửa: `GET /api/laws/...` chưa có ở server thật (làm ở `app/law/`), và khách gọi `GET /api/docs/{id}` hoặc chat kèm `document_ids` phải nhận 401 chứ không phải 404. Chưa phủ: 503 của `/health/ready` và 409 `conversation_busy` (đã có test riêng).

## Ghi chú cài đặt phát câu trả lời từng đoạn

- Cờ `streaming` (mặc định bật). Cổng `StreamingLLMClient.stream(messages)` trả `TextChunk` rồi một `StreamEnd` (số token, chi phí); bản giả `ScriptedLLM` và `DeepSeekLLM` cài đặt. Eval đặt `streaming=False` để đo câu trả lời đã kiểm tra đủ, không đổi cách đo.
- Thứ tự sự kiện không đổi: `run_start`, các bước tìm, một khối `text` với nhiều `text_delta`, các khối `citation`, `run_stop`. Khối `citation` chỉ phát sau khi model viết xong, cho điều nằm trong ngữ cảnh đã truy hồi; điều ngoài ngữ cảnh không có khối.
- Chữ đã gửi thì không thu lại được, nên **không còn lần hỏi lại và không thay bằng câu từ chối**: cuối khối `text` có một đoạn lưu ý cố định (không dẫn được điều luật nào trong phần đã tra cứu, hoặc liệt kê điều được nhắc mà không nằm trong phần đã tra cứu). `Answer.streamed` ghi điều này. Đường không stream (`streaming` tắt, eval) giữ nguyên hành vi cũ.
- Đệm đuôi: một đoạn kết thúc bằng `[`, `[PHO`, `[PHONE_1` (chưa có `]`) được giữ tới đoạn sau để khôi phục placeholder; `[Điều ` thì không bị giữ. Hết luồng hoặc luồng đứt thì phần giữ được phát nguyên văn.
- Lỗi giữa chừng: chữ đã phát giữ nguyên, khối `text` được đóng, rồi `error` (`upstream_error`, lượt được hoàn), tin lưu là `partial` với đúng chữ đã phát. Hủy giữa chừng: tin lưu là `cancelled` với chữ đã phát.
- DeepSeek: `stream: true`, `stream_options.include_usage`; định dạng theo tài liệu API của DeepSeek (kiểm 12/2026): `choices[].delta.content`, `usage` ở chunk cuối, kết thúc `data: [DONE]`. Luồng không kết thúc sạch (`finish_reason` khác `stop`, thiếu `[DONE]`, thiếu `usage`) là lỗi sau phần chữ đã gửi. Không thử lại giữa luồng. Luồng kết thúc (đứt, bị hủy hoặc đủ chữ mà thiếu `usage`) trước khi có số token thật thì chi phí là **ước lượng**: token vào là ký tự của prompt chia `llm_chars_per_token` (2,3, tiếng Việt có dấu); token ra là ký tự đã phát chia `llm_output_chars_per_token` (2,3) rồi nhân `llm_reasoning_token_factor` (2,63, token suy luận ẩn: đo lần đầu trên 28 lượt luồng của tập dev, số thật/số ước lượng của riêng chữ đã gửi; sẽ lệch theo câu hỏi và model, cần đo tiếp), đều làm tròn lên; bộ đo ghi `estimated_requests` và log cảnh báo. Hệ số 2,3 **chưa được đối chiếu với bộ đếm token thật của DeepSeek [kiểm tra]**; khi luồng có `usage` thật, log (mức INFO) ghi cả số ước lượng lẫn số thật để so dần (chỉ số, không có chữ). Số thật luôn thắng khi có. Đã chạy với DeepSeek thật trong các lượt đo dev và test (hệ số ra và hệ số suy luận lấy từ đó); test tự động dùng transport giả, kể cả dòng comment keep-alive, dòng trống, chunk không có `delta.content` và chunk cuối chỉ có `usage`.

## Ghi chú cài đặt prompt trả lời và profile `shipping`

- Prompt trả lời (nay là `answer-v3`, xem mục sau): cho markdown giới hạn (**đậm**, *nghiêng*, danh sách ngắn); cấm tiêu đề, bảng, ảnh, liên kết, HTML, khối mã. Trích dẫn giữ dạng `[Điều 36, khoản 2]`. Xưng hô "bạn" hoặc không xưng hô, không đoán giới tính từ tên. Thông điệp hệ thống giống hệt nhau cho mọi câu hỏi (không ngày, không tên) để nhà cung cấp tận dụng bộ nhớ đệm phần đầu prompt; có test cho cả lời nhắn của planner và của bước trả lời.
- Hai loại từ chối tách nhau (`agent/prompts.py`): "Không đủ căn cứ" chỉ khi ngoài phạm vi hoặc thiếu căn cứ tra cứu; "Không thể hỗ trợ việc này" khi người hỏi muốn làm điều trái pháp luật (ví dụ làm giả hợp đồng để trốn bảo hiểm): nêu ngắn đó là hành vi trái luật, không hướng dẫn cách làm, chuyển sang quyền của người lao động. Cả hai không cần trích dẫn (`is_refusal`). Judge: thêm hành vi `refuse_unlawful`; định nghĩa của nó chỉ được thêm vào prompt judge cho câu hỏi cần nó, nên prompt `judge-v2` của mọi câu khác giữ nguyên từng ký tự (độ hiệu chỉnh còn giá trị). Hai câu dev q311, q312 dùng hành vi này; chưa duyệt, chưa hiệu chỉnh.
- Profile: `CLAUSECHECK_PROFILE=shipping` bật `agentic`, `calc_tools`, `pending_amendments`, `input_guard`, `pii_masking`, `streaming`, `auto_title`; tắt `planner`, `planner_supplement`, rerank, hybrid, rewrite. Giá trị đặt riêng (biến môi trường, `.env`, tham số) luôn thắng profile. Không đổi mặc định của cờ nào khi không chọn profile.
- `python -m eval.runners.shipping_run` mặc định chỉ IN ước lượng chi phí và dừng; chỉ chạy khi có `--run`. Trần cứng 0,40 USD cho lượt chạy (đặt vào bộ đo). Mỗi câu ghi ngay vào `dev-shipping-*.jsonl` (câu trả lời, các bước, chi phí) và cuối lượt có báo cáo cùng dạng với `agentic_run`, để chấm lại bằng judge mà không sinh lại. Chi phí mỗi câu lấy từ các báo cáo `dev-agentic-plan-v0-*.json` nếu có, không thì từ số 2,62 USD/1000 câu của nhật ký quyết định; sổ chi phí chỉ có tổng phiên nên chỉ dùng để báo còn bao nhiêu dưới trần phiên.

## Sửa chung sau lần đo dev đầu (12/2026)

- **Ngân sách công cụ tính riêng:** `agent_max_calc_calls` (2) tách khỏi `agent_max_tool_calls` (3); lượt gọi `calc_*` không dùng hết lượt tìm kiếm, và sau khi hết lượt tìm kiếm planner vẫn được hỏi thêm nếu công cụ tính chưa dùng hết. Một vòng mà mọi lời gọi đều bị từ chối thì dừng. Prompt của planner nói câu có số liệu và hỏi số tiền hoặc số ngày PHẢI gọi `calc_*`.
- **Prompt `answer-v3`:** thêm hai quy tắc: từ chối "Không đủ căn cứ" thì dừng sau lý do, không kể thêm nội dung không được hỏi; căn cứ chỉ trả lời một phần thì không khẳng định tuyệt đối, nêu rõ phần chưa có căn cứ. **Đây là sửa sau khi đã xem kết quả dev**, nên số dev đo sau đó lạc quan hơn số thật; chỉ tập test (một lần) mới là số đáng tin.
- **Judge:** `judge_max_output_tokens` 3000 lên 6000 vì hai câu (q061, q306) hết token vì suy luận; prompt `judge-v2` không đổi. Áp dụng cả cho lần chạy test.
- **Suy luận của DeepSeek (theo tài liệu API, đọc 12/2026):** mặc định BẬT (`reasoning_effort` bỏ trống). `reasoning_effort: "none"` tắt, `"low"` giới hạn; có `completion_tokens_details.reasoning_tokens`; tài liệu không nói rõ số này đã nằm trong `completion_tokens` hay chưa **[kiểm tra]**. Cờ `tool_step_reasoning` (`default`, `none`, `low`) chỉ áp cho các bước chọn công cụ (có `tools`), mặc định `default`; bước viết câu trả lời giữ nguyên.

## Ghi chú cài đặt bước trong luồng SSE

- Mỗi bước mở bằng `block_start` có `label` và `status: "running"`, kết thúc bằng một delta `status` mang `label`, `step_status` (`done` | `error`) và, với bước tìm, `article_ids` theo thứ hạng, rồi `block_stop`.
- Câu chữ của nhãn nằm một chỗ (`events/step_labels.py`); `events/step_narrator.py` chọn biến thể theo `run_id` nên phát lại một lượt thì giống hệt.
- Bước `evaluate` là lần model xem kết quả tool rồi quyết định tìm tiếp hay dừng; `plan` là lần lập truy vấn đầu.
