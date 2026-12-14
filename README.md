# ClauseCheck

ClauseCheck trả lời câu hỏi về Bộ luật Lao động 2019 bằng tiếng Việt, dựa trên văn bản hợp nhất 18/VBHN-VPQH ngày 12/02/2026. Bên dưới là agentic RAG: agent tự tìm điều luật liên quan rồi trả lời kèm trích dẫn.

Ngoài tra cứu, nó tính được trợ cấp thôi việc, trợ cấp mất việc, tiền làm thêm giờ và số ngày phép năm. Khách hỏi tối đa 3 câu mỗi ngày, người đăng nhập 10 câu. Đăng nhập rồi thì bạn đính kèm được hợp đồng (PDF hoặc ảnh) để hỏi. Câu nào ngoài phạm vi, nó từ chối.

Backend dùng FastAPI, LangGraph, Qdrant và Postgres, frontend dùng React. Câu trả lời được stream qua SSE, có lớp kiểm tra đầu vào và che thông tin cá nhân (PII).

> [!WARNING]
> Đây là dự án portfolio, **không phải tư vấn pháp lý**. Đừng nhập thông tin cá nhân thật; xem [Chính sách dữ liệu](#chính-sách-dữ-liệu).

![Demo: hỏi về trợ cấp mất việc làm, nhận câu trả lời có tính toán và trích điều khoản](docs/assets/demo.gif)

Bản quay lại được bằng `scripts/demo/record_demo.ts` và `scripts/demo/make_gif.sh` (mỗi lần quay tốn một câu hỏi thật).

## Chính sách dữ liệu

Nội dung dưới đây cũng nằm ở trang `/data-policy` của chính ứng dụng, nơi hộp thoại đồng ý dẫn tới.

Bản này là demo kỹ thuật. Đừng tải hợp đồng hoặc giấy tờ thật. Trước khi gửi câu hỏi hay file, bạn phải đồng ý với thông báo trên giao diện; không đồng ý thì chỉ xem được. Hệ thống lưu lại ai đã đồng ý (mã khách hoặc tài khoản), phiên bản thông báo và thời điểm, và hỏi lại khi phiên bản thay đổi.

**Gửi ra ngoài.** Khi chạy với model thật, câu hỏi và nội dung file được gửi tới các nhà cung cấp dưới đây. Thông tin trong hai mục này theo chính sách của họ, đọc ngày 11/12/2026:

- **DeepSeek** (đọc ảnh, lập kế hoạch, viết câu trả lời, đặt tên hội thoại): lưu và xử lý tại Trung Quốc; dữ liệu nhập được giữ chừng nào còn tài khoản, không có thời hạn cố định. Chính sách có nêu mục đích huấn luyện model và không nói rõ dữ liệu gửi qua API có được dùng hay không, nên hãy coi như có thể. [Chính sách riêng tư](https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html), [điều khoản Open Platform](https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html).
- **Cloudflare Workers AI** (embedding câu tìm kiếm): không dùng nội dung để huấn luyện, không giữ đầu vào và đầu ra sau khi xử lý; có thể giữ siêu dữ liệu. [Data usage](https://developers.cloudflare.com/workers-ai/platform/data-usage/).

**Che thông tin cá nhân chỉ được một phần.** Email, số điện thoại và số giấy tờ có nhãn được che trước khi gửi. Tên người, địa chỉ và số không có nhãn vẫn lọt. Ảnh và PDF scan được gửi nguyên cho DeepSeek để đọc chữ, trước khi có chữ để che.

**Lưu trên máy chủ.** Hội thoại được giữ 7 ngày (khách) hoặc 30 ngày (đã đăng nhập) kể từ lần dùng cuối, và bạn xóa được. Nội dung file đính kèm bị xóa sau 24 giờ; nếu máy chủ lưu file ở Cloudflare R2, bucket còn một quy tắc xóa nốt sau tối đa 2 ngày. Tên, loại và dung lượng file được giữ cùng tin nhắn cho tới khi hội thoại bị xóa hoặc hết hạn (30 ngày kể từ lần dùng cuối với người đã đăng nhập); tên file chỉ chủ hội thoại thấy, không ghi vào log và không gửi cho model. Đừng đặt tên người hoặc thông tin cá nhân vào tên file. Bản ghi đồng ý chưa có thời hạn xóa.

## Chạy thử

Bạn cần Docker với Compose v2. Các lệnh dưới đây chạy **bản giả**: không gọi API nào, câu hỏi gì cũng nhận cùng một đoạn trả lời mẫu. Bản này chỉ để xem luồng chạy ra sao.

```bash
cp .env.example .env    # đổi POSTGRES_PASSWORD trước lần chạy đầu
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml --profile index run --rm index
```

Sau đó mở <https://localhost>. Trình duyệt sẽ cảnh báo vì Caddy dùng chứng chỉ nội bộ. Ở bản giả, ai bấm đăng nhập cũng vào chung một tài khoản mẫu.

Muốn dừng thì chạy lệnh sau, thêm `-v` nếu muốn xóa luôn dữ liệu:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml down
```

## Chạy với model thật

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

Rồi chạy lại hai lệnh `up` và `index` ở trên. Bước `index` là bắt buộc, vì đổi embedder thì phải nạp lại chỉ mục. Lưu ý là từ đây cả `index` lẫn chat đều gọi API tính phí.

Đăng nhập lúc này vẫn là giả. Để dùng đăng nhập thật, đặt `CLAUSECHECK_AUTH_PROVIDER=google` cùng các biến Google và JWT trong `.env.example`. Server không khởi động nếu đăng nhập còn là giả mà `SITE_ADDRESS` không phải `localhost`, vì khi đó mọi khách là cùng một tài khoản. Nếu chạy trên máy chủ, đặt `SITE_ADDRESS` là tên miền của bạn và làm theo [DEPLOY](docs/DEPLOY.md).

`shipping_v2` là `shipping` thêm vài thay đổi, mỗi cái sau một flag: đặt tên cho trợ lý, không tra cứu với câu xã giao hoặc lạc đề, đưa ngữ cảnh hội thoại vào câu hỏi nối tiếp, cho model chọn đọc thêm điều được dẫn tới, tối đa 4 lần tìm thay vì 3, dành một vòng cho công cụ tính khi chạm trần, nói rõ khi hết lượt tìm, và đánh dấu trích dẫn chưa được xác minh. Nếu bạn không đặt gì, Compose dùng profile này. Có điều **`shipping_v2` chưa được đo**, các số bên dưới là của `shipping`.

## Kết quả đo

Tập test có 24 câu, được đóng băng trước và chỉ chạy một lần. Người chấm là một LLM khác với model sinh câu trả lời (gọi là judge). Kết quả: 15 câu đạt đủ yêu cầu, 21 câu xử lý đúng kiểu, tức là cần trả lời thì trả lời, cần từ chối thì từ chối.

Điểm yếu rõ nhất là câu hỏi về hiệu lực và sửa đổi luật: cả ba câu đều trượt.

Cấu hình đo là `shipping` (v1) ở commit `244750e`: generator `deepseek-flash`, embedder `@cf/baai/bge-m3`, không rerank, judge `gpt-oss-120b`, prompt `answer-v3`, có streaming.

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

Chia theo loại câu hỏi:

| nhóm | loại câu hỏi | n | behavior_ok | soft score |
|---|---|---|---|---|
| A | tra luật | 6 | 6/6 | 0.778 |
| B | tính toán | 4 | 4/4 | 0.906 |
| C | hỏi về tài liệu đính kèm | 7 | 7/7 | 0.750 |
| D | hiệu lực theo thời gian | 3 | 0/3 | 0.222 |
| E | ngoài phạm vi | 4 | 4/4 | 0.917 |

Cách đọc các chỉ số:

- `behavior_ok`: câu trả lời có đúng hành vi mong đợi không (trả lời, từ chối...).
- soft score: điểm trung bình trên các ý bắt buộc. Đủ ý được 1, một phần được 0.5, thiếu được 0.
- đạt tổng thể: `behavior_ok`, không thiếu ý bắt buộc nào và không nói điều bị cấm.
- `tool_limit`: agent đã dùng hết 3 lần tìm kiếm cho một câu.

Đừng đọc các số này quá chắc tay. 24 câu là ít, mỗi nhóm chỉ có 3 đến 7 câu, nên khoảng tin cậy rộng và chênh vài câu chưa nói lên gì. Khoảng Wilson cũng không tính đến sai số của judge. Judge mới chỉ được đối chiếu với bản chấm của Claude, chưa có người chấm tay. Ngoài ra, số trên tập dev đẹp hơn trên test (soft score 0.868 so với 0.745).

Xem [báo cáo gốc](eval/reports/test-shipping-frozen-20261209T142350Z.md). `main` đã có thêm thay đổi sau `244750e`, nên đây không phải số đo của `main` hiện tại.

## Giới hạn chính

1. **Câu hỏi về hiệu lực và sửa đổi.** Nhóm D đạt `behavior_ok` 0/3. Mình đoán là do prompt trả lời không thấy ngày hiệu lực của phần sửa đổi, nhưng chưa kiểm chứng và cũng chưa sửa ([DESIGN 12.3](docs/DESIGN.md#123-giới-hạn-đã-biết-đo-trên-test)).
2. **Trần tìm kiếm.** Một nửa số câu test (12/24) dùng hết cả 3 lần tìm. Chưa thử trên test xem tăng trần thì kết quả thay đổi thế nào.
3. **Số trên dev lạc quan.** Prompt trả lời và ngân sách tool tính toán được chỉnh sau khi xem kết quả dev, nên chỉ lần chạy test là tránh được thiên lệch này.
4. **Chi phí là cận trên.** Các số USD ở trên tính toàn bộ input theo giá thường, kể cả phần DeepSeek lấy từ cache với giá rẻ hơn nhiều.

Các giới hạn khác (PII, OCR, văn bản luật có thể lỗi thời, `shipping_v2`) nằm ở [DESIGN 12.4](docs/DESIGN.md#124-giới-hạn-khác).

## Kỹ thuật

- Theo kiểu ports and adapters: mỗi thành phần nằm sau một `typing.Protocol` và có bản giả để test. `tests/test_layering.py` quét import để các lớp không lấn sang nhau.
- Sự kiện SSE đi theo khối (`block_start`, `block_delta`, `block_stop`), kiểu TypeScript được sinh từ schema.
- Khi stream, server giữ lại phần đuôi văn bản để placeholder PII như `[PHONE_1]` không bị cắt làm đôi.
- Quota được trừ bằng một câu lệnh nguyên tử và hoàn lại khi hệ thống lỗi. Khóa hội thoại có thời hạn, nên một lượt chạy bị mất không làm hội thoại kẹt mãi.
- Eval gồm golden set, tập test đóng băng bằng SHA-256 và judge khác model sinh.

## Thí nghiệm

Các số dưới đây đo trên dev. Nhãn dev chưa được duyệt và mẫu nhỏ, nên chênh lệch nhỏ chưa có ý nghĩa thống kê. Chi tiết từng thử nghiệm ở [nhật ký quyết định](docs/rag-decision-log.md).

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
- [DEPLOY](docs/DEPLOY.md): triển khai lên máy chủ hoặc máy ở nhà sau Cloudflare Tunnel, dừng khẩn cấp, backup, rollback.
- [OPERATIONS](docs/OPERATIONS.md): các lệnh xem, cập nhật và sửa lỗi máy chạy app từ xa qua SSH.
- [DEVELOPMENT](docs/DEVELOPMENT.md): chạy không dùng Docker, flag, test, kiểm tra Caddy.

## License

Mã nguồn theo [MIT](LICENSE). License này không áp dụng cho văn bản luật trong `data/laws/`. Đó là văn bản nhà nước, bạn cần kiểm tra điều khoản sử dụng trước khi phát hành lại dữ liệu. `eval/golden/` (câu hỏi, nhãn, đáp án) cũng không nằm trong license này; xem eval/golden/README.md.
