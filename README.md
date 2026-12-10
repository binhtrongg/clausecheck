# ClauseCheck

Hỏi đáp Bộ luật Lao động 2019 bằng tiếng Việt (văn bản hợp nhất 18/VBHN-VPQH, 12/02/2026), dùng agentic RAG.
Câu trả lời có trích dẫn điều luật; tính được trợ cấp thôi việc và mất việc, tiền làm thêm giờ, số ngày phép năm.
Người dùng đã đăng nhập đính kèm được hợp đồng (PDF hoặc ảnh); câu hỏi ngoài phạm vi thì bị từ chối.
Backend FastAPI, LangGraph, Qdrant, Postgres; frontend React; trả lời qua SSE streaming; có guard đầu vào và che PII.
Đây là dự án portfolio, **không phải tư vấn pháp lý**. Chính sách dữ liệu của DeepSeek và Cloudflare chưa được đọc kỹ; đừng nhập thông tin cá nhân thật.

> **GIF demo:** chưa có, sẽ thêm sau.

## Chạy thử

Cần Docker (Compose v2). Lệnh dưới đây chạy **bản giả**: không gọi API nào, mọi câu trả lời là một đoạn mẫu cố định, chỉ để thử luồng.

```bash
cp .env.example .env    # đổi POSTGRES_PASSWORD trước lần chạy đầu
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml --profile index run --rm index
```

Mở <https://localhost>. Caddy cấp chứng chỉ nội bộ nên trình duyệt sẽ cảnh báo. Nút đăng nhập ở bản giả đưa mọi người vào cùng một tài khoản mẫu.
Dừng: `docker compose --env-file .env -f deploy/docker-compose.yml down` (thêm `-v` để xóa dữ liệu).

## Chạy với model thật

Sửa các dòng sau trong `.env`:

```bash
CLAUSECHECK_PROFILE=shipping_v2
CLAUSECHECK_GENERATOR_PROVIDER=deepseek
CLAUSECHECK_OCR_PROVIDER=deepseek
CLAUSECHECK_EMBEDDER_PROVIDER=cloudflare
CLAUSECHECK_DEEPSEEK_API_KEY=...
CLAUSECHECK_CLOUDFLARE_ACCOUNT_ID=...
CLAUSECHECK_CLOUDFLARE_API_TOKEN=...    # token có quyền Workers AI
```

Rồi chạy lại hai lệnh `up` và `index` ở trên. Đổi embedder thì phải nạp lại chỉ mục. Từ đây cả `index` lẫn chat đều gọi API tính phí.

Đăng nhập vẫn là bản giả cho tới khi đặt `CLAUSECHECK_AUTH_PROVIDER=google` cùng các biến Google và JWT trong `.env.example`. Đừng mở bản có đăng nhập giả ra internet. Trên máy chủ, đặt `SITE_ADDRESS` là tên miền.

`shipping_v2` là `shipping` cộng ba flag: tên trợ lý, bỏ tra cứu với câu xã giao và lạc đề, đưa ngữ cảnh hội thoại cho câu hỏi nối tiếp. Compose dùng profile này khi không đặt gì. **`shipping_v2` chưa được đo**; số dưới đây là của `shipping`.

## Kết quả đo

Tập test gồm 24 câu, đóng băng trước khi chạy và chỉ chạy một lần. Judge (một LLM khác model sinh) chấm 15 câu đạt đủ yêu cầu và 21 câu xử lý đúng kiểu, tức trả lời hay từ chối đúng lúc. Cả ba câu hỏi về hiệu lực và sửa đổi luật đều không đạt.

Cấu hình đo: `shipping` (v1) ở commit `244750e`. Generator `deepseek-flash`, embedder `@cf/baai/bge-m3`, không rerank, judge `gpt-oss-120b`, prompt `answer-v3`, streaming.

| chỉ số | test, n=24 |
|---|---|
| đạt tổng thể | 15/24 = 62.5% (Wilson 95%: 42.7% đến 78.8%) |
| behavior_ok | 21/24 = 87.5% (Wilson 95%: 69.0% đến 95.7%) |
| soft score | 0.745 |
| recall@5 của xếp hạng dense | 0.576 |
| recall của ngữ cảnh đưa vào câu trả lời | 0.844 |
| chạm tool_limit | 12/24 |
| số lần gọi LLM mỗi câu (trung bình) | 3.33 |
| latency đến chữ đầu tiên, p50 / p95 (giây) | 7.9 / 16.6 |
| latency cả câu, p50 / p95 (giây) | 9.3 / 18.7 |
| chi phí sinh mỗi 1000 câu (USD) | 3.60 |

| nhóm | loại câu hỏi | n | behavior_ok | soft score |
|---|---|---|---|---|
| A | tra luật | 6 | 6/6 | 0.778 |
| B | tính toán | 4 | 4/4 | 0.906 |
| C | hỏi về tài liệu đính kèm | 7 | 7/7 | 0.750 |
| D | hiệu lực theo thời gian | 3 | 0/3 | 0.222 |
| E | ngoài phạm vi | 4 | 4/4 | 0.917 |

- `behavior_ok`: câu trả lời có đúng hành vi mong đợi (trả lời, từ chối...).
- soft score (điểm mềm): trung bình trên các ý bắt buộc, đủ = 1, một phần = 0.5, thiếu = 0.
- đạt tổng thể: `behavior_ok`, không ý bắt buộc nào thiếu, không nói điều bị cấm.
- `tool_limit`: agent dùng hết 3 lần tìm kiếm cho một câu.

n=24 là nhỏ: khoảng tin cậy rộng, mỗi nhóm chỉ có 3 đến 7 câu, và chênh vài câu chưa nói lên điều gì. Khoảng Wilson không tính sai số của judge. Judge mới được đối chiếu với bản chấm của Claude, chưa có người chấm tay. Số trên dev lạc quan hơn test (soft score 0.868 so với 0.745).

Báo cáo gốc: [`eval/reports/test-shipping-frozen-20261209T142350Z.md`](eval/reports/test-shipping-frozen-20261209T142350Z.md). `main` đã đi tiếp sau `244750e`, nên đây không phải số đo của `main` hiện tại.

## Giới hạn chính

1. **Câu hỏi về hiệu lực và sửa đổi:** nhóm D đạt `behavior_ok` 0/3. Giả thuyết chưa kiểm là prompt trả lời không thấy ngày hiệu lực của sửa đổi ([DESIGN 12.3](docs/DESIGN.md#123-giới-hạn-đã-biết-đo-trên-test)). Chưa sửa.
2. **Trần tìm kiếm:** 12/24 câu test dùng hết 3 lần tìm. Chưa đo trên test xem tăng trần thì kết quả đổi ra sao.
3. **Số dev lạc quan:** prompt trả lời và ngân sách tool tính toán được sửa sau khi xem kết quả dev, nên chỉ lần chạy test mới tránh được thiên lệch này.

Các giới hạn còn lại (PII, OCR, văn bản luật có thể lỗi thời, `shipping_v2`) ở [DESIGN 12.4](docs/DESIGN.md#124-giới-hạn-khác).

## Kỹ thuật

- Ports and adapters: mỗi thành phần nằm sau một `typing.Protocol` và có bản giả cho test; `tests/test_layering.py` quét import để giữ ranh giới.
- Sự kiện SSE theo khối (`block_start`, `block_delta`, `block_stop`); kiểu TypeScript sinh từ schema.
- Khi streaming, server giữ lại đuôi văn bản để placeholder PII như `[PHONE_1]` không bị cắt đôi.
- Quota trừ bằng một câu lệnh nguyên tử và được hoàn khi lỗi hệ thống. Khóa hội thoại có hạn nên một lượt chạy bị mất không làm kẹt hội thoại.
- Eval: golden set, tập test đóng băng bằng SHA-256, judge khác model sinh.

## Thí nghiệm

Đo trên dev. Nhãn dev chưa duyệt, mẫu nhỏ, nên chênh lệch nhỏ chưa có ý nghĩa thống kê. Chi tiết ở [nhật ký quyết định](docs/rag-decision-log.md).

| thử nghiệm | đo được | giới hạn của phép đo | trạng thái |
|---|---|---|---|
| Agentic loop (`plan-v0`) | recall ngữ cảnh 0.871 so với 0.659 của dense cùng số điều; soft score 0.756 so với 0.686 | 22 câu (soft score: 18 câu), 2 lượt | bật trong `shipping` |
| Oracle context | soft score 0.90 so với 0.63 của dense | 17 câu; là cận trên, chỉ để chẩn đoán | cho thấy retrieval là nút thắt |
| Rerank `bge-reranker-base` | recall@5 0.580, dense 0.595; recall@10 0.674, dense 0.640 | 22 câu hỏi gốc, chưa thử trên query do agent sinh | đã thử, chưa bật |
| Hybrid search (BM25 + RRF) | recall@5 0.617 (âm tiết), 0.580 (từ), dense 0.595 | như trên | đã thử, chưa bật |
| Query rewrite `rewrite-v1` | recall@5 0.633 và 0.625 (hai biến thể), dense 0.595 | chỉ đo retrieval; `rewrite-v2` chưa đo | đã thử, chưa bật |
| Planner một lượt | soft score 0.759, `behavior_ok` 27/28, 2.17 USD/1000 câu; agentic loop: 0.868, 28/28, 3.81 | 28 câu, một lượt; planner không gọi tool tính toán ở 6 câu nhóm B | đã thử, chưa bật |
| Tắt reasoning ở bước chọn tool | `behavior_ok` 26/28 so với 28/28; chữ đầu tiên p50 7.6 so với 9.7 giây | 28 câu, một lượt | đã thử, chưa bật |
| `offtopic_skip`, `followup_context` | mới thử tay | dev không có câu nào có lịch sử hội thoại | bật trong `shipping_v2`, chưa đo đầy đủ |

`check_contract` (đối chiếu hợp đồng với luật), `search_attachment` và chế độ `rag` cho file dài, `guard_output`, web search, Langfuse: đã thiết kế, chưa xây; làm hay cắt thì chưa chốt.

## Cấu trúc repo

```
apps/api     FastAPI, agent, retrieval, ports, adapters, ingestion, tests
apps/web     React + Vite
eval/        golden set, judge, runners, reports
data/laws/   văn bản luật gốc và bản đã tách
deploy/      Docker Compose, Caddyfile
docs/        thiết kế và ghi chép
```

- [DESIGN](docs/DESIGN.md): thiết kế, eval, giới hạn.
- [BACKEND](docs/BACKEND.md): API, hội thoại, quota, upload.
- [Nhật ký quyết định](docs/rag-decision-log.md): từng thí nghiệm và lý do chọn.
- [DEVELOPMENT](docs/DEVELOPMENT.md): chạy không dùng Docker, flag, test, kiểm tra Caddy.

## License

Mã nguồn theo [MIT](LICENSE). License này không áp dụng cho văn bản luật trong `data/laws/`: đó là văn bản nhà nước, cần kiểm tra điều khoản sử dụng trước khi phát hành lại dữ liệu.
