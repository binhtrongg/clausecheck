# Phát triển

## Lệnh

```bash
cd apps/api && uv sync --group experiments
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
uv run uvicorn app.main:app --reload          # API; mặc định lưu trong bộ nhớ, adapter giả
uv run uvicorn contract.mock.app:app          # server giả theo hợp đồng cho giao diện

cd apps/web && pnpm install && pnpm typecheck && pnpm lint && pnpm test
```

## Chấm bằng judge

Mặc định là Cerebras. Judge khác: đặt `CLAUSECHECK_JUDGE_PROVIDER=openai_compatible`, `CLAUSECHECK_JUDGE_BASE_URL`, `CLAUSECHECK_JUDGE_MODEL` (và `CLAUSECHECK_JUDGE_API_KEY` nếu endpoint cần). Chỉ gửi `model` và `messages`.

Trong `apps/api`, với `PYTHONPATH=.:../..`; báo cáo câu trả lời nằm ở `eval/reports`:

```
uv run python -m eval.runners.judge_run REPORT.json [...] --dry-run   # chỉ đếm, không gọi mạng
uv run python -m eval.runners.judge_run REPORT.json [...]             # chạy; chạy lại để tiếp tục
uv run python -m eval.runners.judge_agreement ../../eval/judge/set2/judge_outputs.jsonl
```

- Điều tiết: `--concurrency` (2), `--min-interval` (1 giây), `--max-retries` (5 mỗi mẫu), `--max-wait-total` (giây, mặc định không giới hạn). Nhiều mẫu bị 429 liền nhau thì nghỉ dài (`CLAUSECHECK_JUDGE_QUOTA_STREAK`, `CLAUSECHECK_JUDGE_QUOTA_PAUSE_S`) rồi tự chạy tiếp.
- Mẫu "lỗi judge" không có điểm. Chạy lại lệnh sẽ thử lại chúng cùng các mẫu chưa chấm; `--retry-failed-only` chỉ thử lại mẫu lỗi.
- Kết quả của mỗi judge nằm trong thư mục `eval/reports/*-judge/` riêng. Tập test và bản đo `shipping` v1 cần `--allow-new-judge` khi chấm bằng judge khác.

## Profile và flag

`CLAUSECHECK_PROFILE=shipping` bật: agentic loop (`plan-v0`, tối đa 3 lần tìm, 2 lần tính), tool tính toán, ghi chú luật chờ hiệu lực, guard đầu vào, che PII, streaming, đặt tên hội thoại. Tắt: planner, rerank, hybrid, rewrite. `shipping_v2` xem [DESIGN](DESIGN.md) mục 3.3. Đồ thị dẫn chiếu giữa các điều kiểm bằng `uv run python -m ingestion.check.xref` (trong `apps/api`, chạy offline). Không chọn profile thì các tầng agentic đều tắt. Docker Compose dùng `shipping_v2` khi không đặt gì; chạy ngoài Docker thì tự đặt biến này.

Mỗi flag đặt riêng bằng `CLAUSECHECK_<TÊN>` và luôn thắng profile, ví dụ `CLAUSECHECK_PLANNER=true` hoặc `CLAUSECHECK_AUTO_TITLE=false`. Nhà cung cấp chọn theo từng thành phần trong `.env` (xem `.env.example`).

`shipping` là cấu hình đã đo ở commit `244750e` (tag `eval-frozen-244750e`), khi chưa có `auto_title`; flag này không đổi câu trả lời.

### Cờ truy hồi (thử nghiệm)

Không profile nào bật. Đặt bằng env, dùng được cả khi agentic bật (câu truy vấn của agent đi qua cùng retriever).

| Biến (`CLAUSECHECK_…`) | Mặc định | Tác dụng |
|---|---|---|
| `HYBRID_SEARCH` | `false` | BM25 trong bộ nhớ gộp với dense bằng RRF. `RRF_K` (60), `HYBRID_CANDIDATES` (50 điều mỗi nhánh), `SPARSE_TOKENIZER` (`bigram`, `bigram_folded`, `syllable`, `word`) |
| `RERANK` | `false` | cross-encoder xếp lại `RERANK_CANDIDATES` (20) điều. Cần `RERANKER_PROVIDER=cloudflare`. Quá `RERANK_TIMEOUT_S` (3) hoặc lỗi thì giữ thứ tự trước đó; lời gọi bị hủy được ước lượng vào sổ chi phí |
| `EXPLICIT_ARTICLE_LOOKUP` | `false` | truy vấn nêu “Điều N” thì đưa điều đó lên đầu, các kết quả khác giữ nguyên |

Đo lại trên dev (chỉ embed và rerank, trần 0,10 USD cộng dồn): trong `apps/api`, `PYTHONPATH=.:../.. uv run python -m eval.runners.retrieval_flags`.

## Test với Postgres thật

Chạy khi có `DATABASE_URL`. Test xóa hết bảng, nên chỉ chạy khi tên database chứa `test` và đặt `ALLOW_DB_WIPE=1` (CI đặt sẵn trên service container):

```bash
ALLOW_DB_WIPE=1 DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/clausecheck_test uv run pytest -m integration tests/contract
```

Một số test `integration` khác gọi dịch vụ trả phí; đừng chạy cả bộ `-m integration`.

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

## Stack Docker

`caddy`, `web` (build bản tĩnh rồi thoát), `api`, `qdrant`, `postgres`. Chỉ Caddy mở cổng (80 và 443); API, Qdrant và Postgres nằm trong mạng Docker. API chạy `alembic upgrade head` rồi mới phục vụ.

## Chạy với model thật

Chuyển từ README. Bản giả (không gọi API) chạy bằng các lệnh ở README, mục "Chạy thử cục bộ".

Sửa các dòng này trong `.env`:

```bash
CLAUSECHECK_PROFILE=shipping_v2
CLAUSECHECK_GENERATOR_PROVIDER=deepseek
CLAUSECHECK_OCR_PROVIDER=deepseek
CLAUSECHECK_EMBEDDER_PROVIDER=cloudflare
CLAUSECHECK_DEEPSEEK_API_KEY=...
CLAUSECHECK_CLOUDFLARE_ACCOUNT_ID=...
CLAUSECHECK_CLOUDFLARE_API_TOKEN=...    # token có quyền Workers AI
```

Rồi chạy lại hai lệnh `up` và `index` trong README. Bước `index` là bắt buộc, vì đổi embedder thì phải nạp lại chỉ mục. Lưu ý là từ đây cả `index` lẫn chat đều gọi API tính phí.

Đăng nhập lúc này vẫn là giả. Để dùng đăng nhập thật, đặt `CLAUSECHECK_AUTH_PROVIDER=google` cùng các biến Google và JWT trong `.env.example`. Server không khởi động nếu đăng nhập còn là giả mà `SITE_ADDRESS` không phải `localhost`, vì khi đó mọi khách là cùng một tài khoản. Nếu chạy trên máy chủ, đặt `SITE_ADDRESS` là tên miền của bạn và làm theo [DEPLOY](docs/DEPLOY.md).

`shipping_v2` là `shipping` thêm vài thay đổi, mỗi cái sau một flag: đặt tên cho trợ lý, không tra cứu với câu xã giao hoặc lạc đề, đưa ngữ cảnh hội thoại vào câu hỏi nối tiếp, cho model chọn đọc thêm điều được dẫn tới, tối đa 4 lần tìm thay vì 3, dành một vòng cho công cụ tính khi chạm trần, nói rõ khi hết lượt tìm, và đánh dấu trích dẫn chưa được xác minh. Nếu bạn không đặt gì, Compose dùng profile này. Có điều `shipping_v2` chưa được đo trên tập test; số test công bố là của `shipping` (v1). Lần đo dev ngày 14/12/2026 nằm ở [nhật ký quyết định](rag-decision-log.md).

## Kỹ thuật đáng chú ý

- Theo kiểu ports and adapters: mỗi thành phần nằm sau một `typing.Protocol` và có bản giả để test. `tests/test_layering.py` quét import để các lớp không lấn sang nhau.
- Sự kiện SSE đi theo khối (`block_start`, `block_delta`, `block_stop`), kiểu TypeScript được sinh từ schema.
- Khi stream, server giữ lại phần đuôi văn bản để placeholder PII như `[PHONE_1]` không bị cắt làm đôi.
- Quota được trừ bằng một câu lệnh nguyên tử và hoàn lại khi hệ thống lỗi. Khóa hội thoại có thời hạn, nên một lượt chạy bị mất không làm hội thoại kẹt mãi.
- Eval gồm golden set, tập test đóng băng bằng SHA-256 và judge khác model sinh.
