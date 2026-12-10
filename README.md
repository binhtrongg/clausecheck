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

## Giới hạn đã biết

- **Nhóm D (hiệu lực và sửa đổi) là điểm yếu đã đo:** `behavior_ok` 0/3 trên test. Ghi chú `pending_amendments` được gắn ở 0/3 câu, so với 2/2 trên dev; hai tỷ lệ này không so sánh được vì ba câu test hỏi về điều không nằm trong danh sách sửa đổi chờ hiệu lực. Chưa sửa, vì tập test chỉ dùng một lần.
- **Số dev lạc quan:** điểm mềm dev 0,868 so với test 0.745. Prompt trả lời và ngân sách công cụ tính được sửa sau khi xem kết quả dev.
- **12/24 câu test chạm trần 3 lần tìm kiếm.** Giữ nguyên trần.

Phân tích nguyên nhân có thể ở nhóm D (giả thuyết) nằm ở [`docs/DESIGN.md`](docs/DESIGN.md) mục 12.3.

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

Với embedder `fake` việc này miễn phí nhưng câu trả lời chỉ để thử luồng. Với `cloudflare` bước này
gọi dịch vụ trả phí: đặt khóa trong `.env` và tự quyết định khi nào chạy.

Dừng: `docker compose --env-file .env -f deploy/docker-compose.yml down` (thêm `-v` để xóa cả dữ liệu).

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
