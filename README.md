# ClauseCheck: trợ lý hỏi đáp luật lao động

Hỏi đáp về Bộ luật Lao động, câu trả lời có trích dẫn điều luật. **Đây không phải tư vấn pháp lý.**

Thiết kế nằm ở [`docs/DESIGN.md`](docs/DESIGN.md) và [`docs/BACKEND.md`](docs/BACKEND.md);
quy tắc làm việc ở [`.claude/CLAUDE.md`](.claude/CLAUDE.md).

## Chạy bằng một lệnh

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
câu lạc đề được trả lời ngay, không tra cứu). Docker Compose dùng `shipping_v2` trừ khi đặt
`CLAUSECHECK_PROFILE` trong `.env`. Chạy ngoài Docker thì tự đặt biến này.

**Giới hạn:**
- Câu lạc đề do agent tự quyết, chưa có số đo độ chính xác.
- Trong hội thoại, chỉ câu cảm ơn, tạm biệt, chào thuần túy mới được bỏ tra cứu.
- Bước lập kế hoạch không đọc lịch sử, nên câu nối tiếp ngắn ("ví dụ đi", "vậy thì sao?") thường không tìm được điều nào và bị trả lời "không đủ căn cứ". `shipping` (v1) cũng vậy.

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
