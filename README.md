# ClauseCheck: trợ lý hỏi đáp luật lao động

Hỏi đáp về Bộ luật Lao động, câu trả lời có trích dẫn điều luật. **Đây không phải tư vấn pháp lý.**

Thiết kế nằm ở [`docs/DESIGN.md`](docs/DESIGN.md) và [`docs/BACKEND.md`](docs/BACKEND.md);
quy tắc làm việc ở [`.claude/CLAUDE.md`](.claude/CLAUDE.md).

## Kết quả đo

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

**n=24 là nhỏ:** khoảng tin cậy rất rộng, chênh lệch vài câu chưa nói lên điều gì, và mỗi nhóm chỉ có 3 đến 7 câu. Khoảng Wilson coi các câu là độc lập và không tính sai số của judge.

Sinh: `deepseek-flash`; embedder `@cf/baai/bge-m3`; không rerank; judge `gpt-oss-120b`; prompt `answer-v3`; streaming. Chạy bằng `pipeline.run`, không qua lớp guard của chat. Báo cáo gốc: `eval/reports/test-shipping-frozen-20261209T142350Z.md`.

Số đo ở commit `244750e`. Báo cáo ghi `244750e-dirty` chỉ do file chưa theo dõi; file được theo dõi không đổi. `main` đã đi tiếp sau đó (thêm đặt tên hội thoại, nhãn bước và payload SSE, giao diện), nên số này không phải số đo của `main` hiện tại.

## Cấu hình giao hàng và cách đổi

`CLAUSECHECK_PROFILE=shipping` bật: vòng agentic (`plan-v0`, tối đa 3 lần tìm, 2 lần tính), công cụ tính, ghi chú luật chờ hiệu lực, guard đầu vào, che PII, streaming, đặt tên hội thoại. Tắt: planner, rerank, hybrid, rewrite. Không chọn profile thì các tầng agentic đều tắt.
Docker Compose chạy `shipping_v2` (`shipping` cộng tên trợ lý, bỏ tra cứu với câu xã giao và ngữ cảnh cho câu nối tiếp, chưa đo): xem [Hai cấu hình](#hai-cấu-hình).

Mỗi cờ đặt riêng bằng biến môi trường `CLAUSECHECK_<TÊN>` và luôn thắng profile, ví dụ `CLAUSECHECK_PLANNER=true` hoặc `CLAUSECHECK_AUTO_TITLE=false`. Nhà cung cấp chọn theo từng thành phần trong `.env` (xem `.env.example`).

Cấu hình đo trên test là `shipping` tại commit `244750e`, khi chưa có `auto_title` (cờ này không đổi câu trả lời).

## Đã thử và không bật

Đo trên tập dev, số lạc quan, chênh lệch nhỏ chưa có ý nghĩa thống kê. Chi tiết ở [`docs/rag-decision-log.md`](docs/rag-decision-log.md).

| thử nghiệm | kết quả trong thiết lập đã đo | quyết định |
|---|---|---|
| Rerank `bge-reranker-base` (câu hỏi gốc, 22 câu) | recall@5 0,580 so với 0,595 của dense | tắt; chưa thử trên truy vấn do agent sinh |
| Hybrid BM25 + RRF (câu hỏi gốc, 22 câu) | recall@5 0,617 (âm tiết), 0,580 (từ) | giữ dense; chưa thử trên truy vấn do agent sinh |
| Viết lại câu hỏi `rewrite-v1` | recall@5 0,633 / 0,625 | tắt, giúp quá nhẹ |
| Planner một lượt (28 câu) | điểm mềm 0,759 so với 0,868 của vòng agentic; 2,17 so với 3,81 USD/1000 câu | không chọn |
| Tắt suy luận ở bước chọn công cụ | `behavior_ok` 26/28 so với 28/28 | không chọn |

Điều đã giúp: oracle context (điểm mềm 0,90 so với 0,63 của dense, 17 câu) cho thấy truy hồi là nút thắt, và vòng agentic (`plan-v1`) có recall ngữ cảnh 0,883 so với 0,674 của dense lấy cùng số điều.

## Kỹ thuật đáng chú ý

- **Ports and adapters:** mỗi thành phần sau một `typing.Protocol`, bản giả cho test; `tests/test_layering.py` quét import để giữ ranh giới.
- **SSE theo khối:** `block_start` / `delta` / `stop`, kiểu TypeScript sinh từ schema, test hợp đồng chạy cả với server thật.
- **Stream và che PII:** giữ lại đuôi văn bản để placeholder như `[PHONE_1]` không bị cắt đôi.
- **Quota:** trừ lượt bằng một câu lệnh nguyên tử, hoàn lượt khi lỗi hệ thống.
- **Khóa hội thoại có hạn:** lượt chạy biến mất không làm kẹt hội thoại.
- **Eval:** judge khác model sinh; tập test đóng băng bằng SHA-256 và chạy đúng một lần.

## Giới hạn đã biết

- **Nhóm D (hiệu lực và sửa đổi) là điểm yếu đã đo:** `behavior_ok` 0/3 trên test. Ghi chú `pending_amendments` được gắn ở 0/3 câu, so với 2/2 trên dev; hai tỷ lệ này không so sánh được vì ba câu test hỏi về điều không nằm trong danh sách sửa đổi chờ hiệu lực. Chưa sửa, vì tập test chỉ dùng một lần.
- **Số dev lạc quan:** điểm mềm dev 0,868 so với test 0.745. Prompt trả lời và ngân sách công cụ tính được sửa sau khi xem kết quả dev.
- **12/24 câu test chạm trần 3 lần tìm kiếm.** Giữ nguyên trần.
- Tên người trong câu văn không bị che; số không có nhãn (CCCD, mã số thuế) cũng vậy.
- Ảnh và PDF scan gửi nguyên cho DeepSeek để đọc chữ, trước khi có chữ để che.
- Chính sách lưu và dùng dữ liệu của DeepSeek và Cloudflare chưa được đọc; phải đọc trước khi có người dùng thật.
- Câu trả lời đang stream chưa được quét PII rò rỉ hay lộ prompt.
- Judge đối chiếu với bản chấm của Claude, chưa có người chấm tay; nhãn dev chưa duyệt.
- File đính kèm dài quá ngưỡng bị từ chối (422); chưa đo OCR trên ảnh chụp thật.
- Rate limit nằm trong bộ nhớ, chỉ đúng cho một tiến trình API.
- Kho luật là văn bản hợp nhất 18/VBHN-VPQH (12/02/2026), có thể lỗi thời với sửa đổi được thông qua hoặc có hiệu lực sau ngày đó (ví dụ Điều 139: văn bản ghi nội dung có hiệu lực từ 01/07/2026, không còn nội dung trước đó). Câu trả lời có thể sai hoặc lỗi thời.

Phân tích nguyên nhân có thể ở nhóm D (giả thuyết) nằm ở [`docs/DESIGN.md`](docs/DESIGN.md) mục 12.3.

## Chạy bằng một lệnh

> **Đây là dự án portfolio, không phải tư vấn pháp lý; đừng nhập thông tin cá nhân thật.** Chính sách dữ liệu của DeepSeek và Cloudflare chưa được xem xét kỹ.

Cần Docker (Compose v2). Từ thư mục gốc:

```bash
cp .env.example .env        # đổi POSTGRES_PASSWORD; mặc định mọi adapter là bản giả, chạy offline
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
```

Mở <https://localhost> (Caddy tự cấp chứng chỉ nội bộ; trình duyệt sẽ cảnh báo, đó là bình thường khi chạy local).
Chạy thật trên máy chủ thì đặt `SITE_ADDRESS` trong `.env` là tên miền của bạn.

Stack gồm năm dịch vụ: `caddy`, `web` (build bản tĩnh rồi thoát), `api`, `qdrant`, `postgres`.
**Chỉ Caddy mở cổng (80 và 443).** API, Qdrant và Postgres chỉ nằm trong mạng Docker.
API chạy `alembic upgrade head` rồi mới phục vụ.

Điều luật chưa có trong Qdrant ở lần chạy đầu. Nạp một lần, bằng embedder đặt trong `.env`:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml --profile index run --rm index
```

Với embedder `fake` việc này miễn phí. Mô hình sinh `fake` trả lời mọi câu bằng một đoạn mẫu cố định (có nói rõ đây không phải nội dung luật), nên chỉ dùng để thử luồng; với `shipping_v2` bản giả không tra cứu điều nào. Với `cloudflare` bước này
gọi dịch vụ trả phí: đặt khóa trong `.env` và tự quyết định khi nào chạy.

Dừng: `docker compose --env-file .env -f deploy/docker-compose.yml down` (thêm `-v` để xóa cả dữ liệu).

## Hai cấu hình

| Profile | Dùng cho | Số đo |
|---|---|---|
| `shipping` (v1) | tái hiện số đã đo; mặc định của runner eval | đã đo ở commit `244750e` (tag `eval-frozen-244750e`): điểm mềm 0,745 trên test, chi phí sinh 0,0036 USD/câu |
| `shipping_v2` | bản chạy thật và demo | **chưa đo lại** (kể cả chi phí), sẽ đo khi có kinh phí |

`shipping_v2` = `shipping` + `persona_dam` (trợ lý xưng là Mr. Đam) + `offtopic_skip` (chào hỏi,
câu lạc đề được trả lời ngay, không tra cứu) + `followup_context` (bước lập kế hoạch được biết các câu
hỏi trước, nên câu nối tiếp được tra cứu). Docker Compose dùng `shipping_v2` trừ khi đặt
`CLAUSECHECK_PROFILE` trong `.env`. Chạy ngoài Docker thì tự đặt biến này.

**Giới hạn:**
- Câu lạc đề do agent tự quyết, chưa có số đo độ chính xác.
- Trong hội thoại, chỉ câu cảm ơn, tạm biệt, chào thuần túy mới được bỏ tra cứu.
- Ở `shipping` (v1), bước lập kế hoạch không đọc lịch sử, nên câu nối tiếp ngắn ("ví dụ đi", "vậy thì sao?") thường không tìm được điều nào và bị trả lời "không đủ căn cứ".
- `followup_context` **chưa đo trên dev** (bộ câu dev không có câu nào có lịch sử), mới thử tay. Lượt nối tiếp có tra cứu nên tốn hơn.
- Bước trả lời chỉ tin căn cứ của lượt hiện tại: hỏi "giải thích thêm" mà lượt này không tìm lại đúng điều cũ thì câu trả lời có thể rút lại ý đã nêu trước đó.
- Câu nối tiếp mơ hồ cho kết quả không ổn định: cùng một kịch bản thử tay, "ví dụ đi" sau câu "làm 8 tháng thì sao?" có lần lấy 8 tháng, có lần quay về 3 năm đã nêu lúc đầu.
- Nhắn "ok" giữa cuộc trò chuyện không được tính là câu xã giao, nên câu đáp còn kèm dòng cảnh báo "không dẫn được điều luật nào".

### Có thể làm tiếp

- Hội thoại rất dài: bước lập kế hoạch chỉ nhớ 4 tin người dùng gần nhất. Cần một công cụ tra lại phần lịch sử cũ hơn cửa sổ, chưa làm.
- Đo `followup_context` bằng một bộ câu nhiều lượt có nhãn.

## Kiểm tra lối vào (Caddy -> API)

```bash
scripts/check_edge.sh
```

Dựng stack thật bằng adapter giả (không gọi dịch vụ trả phí) rồi kiểm.

> **Script từ chối chạy khi thư mục có `.env`**, để không dùng nhầm khóa thật; nó tự tạo `.env` giả từ
> `.env.example` rồi xóa đi. Khi kiểm, chạy trong một bản checkout hoặc worktree riêng chưa có `.env`
> (`git worktree add ../clausecheck-check main`), hoặc tạm đổi tên `.env` của bạn.

Nó kiểm:

1. `/health` (tiến trình còn sống) và `/health/ready` (kiểm được Postgres và Qdrant) trả lời qua Caddy, `/` trả về trang web;
   dừng Qdrant thì `/health/ready` là 503 và nêu `qdrant`, còn `/health` vẫn 200.
2. **Địa chỉ IP**: gửi `X-Forwarded-For` giả qua Caddy không đổi địa chỉ API thấy (cùng một client vẫn bị giới hạn),
   và hai client khác nhau được phân biệt (API thấy địa chỉ thật, không phải địa chỉ của Caddy).
   Cách làm tay: gọi `GET /api/auth/google/login` hai lần từ cùng một máy với `X-Forwarded-For` khác nhau
   khi `CLAUSECHECK_RATE_LIMIT_AUTH_PER_IP=1`; lần hai phải là 429.
3. **SSE**: một lượt chậm đi qua Caddy tới từng sự kiện một, không bị nén (`Content-Encoding` trống)
   và không bị giữ lại tới cuối.

API chỉ tin `X-Forwarded-For` từ mạng `edge` (`EDGE_SUBNET`, mặc định `172.30.0.0/24`), nơi chỉ có Caddy và API.

## Phát triển

```bash
cd apps/api && uv sync --group experiments
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
uv run uvicorn app.main:app --reload          # API; mặc định lưu trong bộ nhớ, adapter giả
uv run uvicorn contract.mock.app:app          # server giả theo hợp đồng cho giao diện

cd apps/web && pnpm install && pnpm typecheck && pnpm lint && pnpm test
```

Test với Postgres thật chạy khi có `DATABASE_URL`. Chúng xóa hết bảng, nên chỉ chạy khi tên database chứa `test` và đặt `ALLOW_DB_WIPE=1` (CI đặt sẵn trên service container):

```bash
ALLOW_DB_WIPE=1 DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/clausecheck_test uv run pytest -m integration tests/contract
```

Một số test `integration` khác gọi dịch vụ trả phí; đừng chạy cả bộ `-m integration`.
