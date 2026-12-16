# ClauseCheck

[English](README.md)

Trợ lý hỏi đáp Bộ luật Lao động Việt Nam. Bạn hỏi bằng tiếng Việt, nó tìm các điều luật liên quan rồi trả lời kèm trích dẫn. Demo: https://askdam.tooldi.ai

![Demo: hỏi về trợ cấp mất việc làm, nhận câu trả lời có tính toán và trích điều khoản](docs/assets/demo.gif)

Đây là dự án cá nhân, không phải tư vấn pháp lý. Đừng nhập thông tin cá nhân thật. Phần chi tiết sâu nằm trong `docs/` (tiếng Việt); README này viết để đọc riêng cũng đủ hiểu.

## Vì sao tôi làm cái này

Câu hỏi về luật lao động rất hay gặp: bị cho nghỉ thì được trợ cấp bao nhiêu, làm thêm giờ tính thế nào, báo trước mấy ngày. Người hỏi thường nhận về câu trả lời không dẫn điều nào, hoặc mỗi người nói một kiểu. Tôi muốn thử làm một trợ lý trả lời kèm điều khoản để đối chiếu được, và tính tiền bằng công thức thay vì đoán.

## Làm được gì

- Trả lời câu hỏi về Bộ luật Lao động 2019 và trích điều khoản. Căn cứ là văn bản hợp nhất 18/VBHN-VPQH ngày 12/02/2026. Câu ngoài luật lao động thì nó từ chối.
- Tính trợ cấp thôi việc, trợ cấp mất việc, tiền làm thêm giờ và số ngày phép năm bằng công cụ tính riêng, không để model tự nhẩm.
- Đăng nhập rồi thì đính kèm được hợp đồng (PDF hoặc ảnh) để hỏi về nội dung. Chưa làm: đối chiếu cả hợp đồng với luật, và tìm trong file dài.
- Hạn mức: khách 3 câu mỗi ngày, người đăng nhập 10 câu và 5 lượt tải file.

Một câu trả lời mẫu từ demo thật, lấy từ chữ trên trang với tư cách khách mới. Câu hỏi: "Tôi làm 5 năm 3 tháng, lương 10 triệu, công ty cho nghỉ vì cắt giảm việc. Tôi được trợ cấp bao nhiêu?" Câu trả lời được rút gọn bằng [...]. Mỗi "Điều N · khoản M" là một nhãn trích dẫn trên giao diện. GIF ở trên là lần chạy khác nên chữ có thể không trùng.

<details>
<summary>Câu trả lời mẫu</summary>

```
55.000.000 đồng (5,5 tháng lương × 10 triệu đồng), theo kết quả tính trợ cấp mất việc làm.

Công ty cho thôi việc do thay đổi cơ cấu, công nghệ hoặc vì lý do kinh tế thì phải trả trợ cấp mất việc làm Điều 42 · khoản 5; trường hợp này chấm dứt hợp đồng theo Điều 34 · khoản 11.
Mức trợ cấp: mỗi năm làm việc trả 01 tháng tiền lương, ít nhất bằng 02 tháng tiền lương Điều 47 · khoản 1. Với 5,5 năm, mức 5,5 tháng lương cao hơn sàn 02 tháng.
Thời gian tính trợ cấp = thời gian làm việc thực tế trừ thời gian đã tham gia bảo hiểm thất nghiệp và thời gian đã được chi trả trợ cấp Điều 47 · khoản 2. Tiền lương tính trợ cấp là bình quân 06 tháng liền kề theo hợp đồng lao động trước khi mất việc Điều 47 · khoản 3.

Lưu ý về con số:

Giả định bạn chưa đóng bảo hiểm thất nghiệp và chưa từng nhận trợ cấp thôi việc/mất việc làm (giả định mặc định của công cụ tính). Nếu đã đóng bảo hiểm thất nghiệp, thời gian tính và số tiền sẽ thấp hơn.
3 tháng lẻ được tính là nửa năm theo hướng dẫn của Chính phủ (giả định mặc định, nghị định hướng dẫn nằm ngoài kho luật được cung cấp nên chưa đối chiếu).

Hai điểm cần kiểm tra thêm:

Trợ cấp này chỉ áp dụng khi lý do thôi việc đúng là thay đổi cơ cấu, công nghệ theo Điều 42 · khoản 1 hoặc vì lý do kinh tế theo Điều 42 · khoản 2. [...]

Trước khi cho thôi việc, công ty phải trao đổi ý kiến với tổ chức đại diện người lao động tại cơ sở [...] và thông báo trước 30 ngày cho Ủy ban nhân dân cấp tỉnh và cho bạn Điều 42 · khoản 6; [...]
```

Con số là 5,5 tháng lương, tức 55.000.000 đồng. Câu trả lời nêu căn cứ (Điều 42 cho lý do, Điều 47 cho mức, tiền lương tính trợ cấp và thời gian tính), rồi liệt kê các giả định (chưa đóng bảo hiểm thất nghiệp, chưa nhận trợ cấp trước đó, cách làm tròn 3 tháng lẻ). Nó nói rõ quy tắc làm tròn nằm trong một nghị định ngoài kho luật, và kết bằng hai điểm nên kiểm tra, đều lấy từ Điều 42.

</details>

## Cách hoạt động

RAG (retrieval-augmented generation) nghĩa là model không trả lời từ trí nhớ. Nó tìm đoạn văn trong một kho tài liệu trước, rồi trả lời dựa trên những gì tìm được. Ở đây kho là 220 điều ("Điều") của Bộ luật Lao động. Điều là đơn vị đánh số của luật, gồm các khoản. Thường mỗi Điều là một đoạn (chunk) trong chỉ mục.

```mermaid
flowchart LR
    A["Browser"] --> B["API: consent, quota, guard"]
    B --> C["Agent: search, calculate, answer"]
    C -. "SSE stream with citations" .-> A
    C --- E[("Qdrant: law articles")]
    C --- F["DeepSeek, Cloudflare AI"]
    B --- G[("Postgres")]
```

- Model chọn công cụ (`search_law`, `get_article`, `read_articles`, `calc_*`) và được tìm tối đa 4 lần mỗi câu ở `shipping_v2` (bản demo) và 3 lần ở `shipping` v1 (bản đã đo trong kết quả v1 bên dưới).
- Vòng lặp dừng bằng `enough` (không gọi thêm công cụ), `tool_limit` (hết lượt tìm) hoặc `token_budget` (30.000 token của bước lập kế hoạch). Sau 60 giây tìm kiếm, hoặc khi bước lập kế hoạch lỗi, nó chuyển sang tìm dense thuần nếu chưa tìm được gì.
- Công cụ tính làm phần số học của trợ cấp thôi việc, làm thêm giờ và ngày phép. Model không tự tính tiền.

Sơ đồ đầy đủ của vòng lặp và thứ tự các bước cho một câu hỏi nằm ở [DESIGN mục 3.3a](docs/DESIGN.md#33a-sơ-đồ-vòng-lặp-agent-và-thứ-tự-xử-lý-một-câu-hỏi).

Mỗi thành phần nằm sau một cổng `typing.Protocol` (embedder, reranker, kho vector, LLM client, OCR, quota, run log và các cổng khác). Chỉ composition root tạo adapter cụ thể, và mỗi cổng có bản giả để test. `tests/test_layering.py` quét import để các lớp không lấn sang nhau. Câu trả lời stream thành các khối SSE (`block_start`, `block_delta`, `block_stop`). Kiểu TypeScript của sự kiện được sinh từ schema của backend.

## Đánh giá

Phương pháp. Golden set có các câu hỏi gắn nhãn, chia năm nhóm. Mỗi tập test được đóng băng bằng mã SHA-256 trước khi đo và chỉ chạy một lần, nên không dùng nó để chỉnh hệ thống. Có hai tập: v1 (24 câu) và v2, held-out (46 câu). Judge là một LLM khác họ model với model sinh (Cerebras `gpt-oss-120b` chấm đầu ra của DeepSeek). 

### v1: tập test 24 câu

Profile `shipping` (v1), commit `244750e`, generator `deepseek-flash`, embedder `@cf/baai/bge-m3`, không rerank.

| nhóm | loại câu hỏi | n | behavior_ok | điểm mềm |
|---|---|---|---|---|
| A | tra luật | 6 | 6/6 | 0,778 |
| B | tính toán | 4 | 4/4 | 0,906 |
| C | tài liệu đính kèm | 7 | 7/7 | 0,750 |
| D | hiệu lực và sửa đổi luật | 3 | 0/3 | 0,222 |
| E | ngoài phạm vi | 4 | 4/4 | 0,917 |
| tất cả | | 24 | 21/24 | 0,745 |

`behavior_ok` hỏi hệ thống có làm đúng loại việc không: cần trả lời thì trả lời, cần từ chối thì từ chối. Điểm mềm là trung bình trên các ý bắt buộc (đủ ý 1, một phần 0,5, thiếu 0). Đạt tổng thể (đúng hành vi, không thiếu ý nào, không nói điều bị cấm) là 15/24. Các số khác: 3,33 lần gọi LLM mỗi câu, chữ đầu tiên p50 7,9 giây và p95 16,6 giây, chi phí sinh 3,60 USD mỗi 1000 câu (không gồm judge, giá ngoài giờ cao điểm). Chi phí này tính toàn bộ input theo giá đầy đủ, kể cả phần input nhà cung cấp lấy từ cache, nên là cận trên.

Điểm yếu đã đo là nhóm D: 0/3. Giả thuyết của tôi, chưa kiểm chứng, là prompt trả lời không thấy ngày hiệu lực của phần sửa đổi. Tôi không chạy lại v1, vì tập test chỉ dùng một lần. Một thay đổi sau đó (`answer-v4`, PR #93) cho prompt lập kế hoạch và prompt trả lời thấy thông tin sửa đổi.

Tin các số này đến đâu. 24 câu là ít. Khoảng Wilson 95% của behavior_ok là 69,0% đến 95,7%, và khoảng này không tính sai số của judge. Judge được hiệu chỉnh bằng bản chấm của Claude, không phải người chấm, qua hai vòng, mỗi vòng 10 câu dev. Vòng đầu (10 câu) lộ lỗi của `judge-v1` và dẫn tới `judge-v2`. Ở vòng hai, `judge-v2` đồng thuận với Claude về behavior_ok ở 10/10 câu và về 31 trên 36 verdict từng ý (33 trên 36 nếu chỉ so covered hay không). Trên dev, judge phụ (`gpt-6-luna`) chấm lại cùng 28 câu và cùng câu trả lời đã lưu, trong hai lần chạy, nên đây không phải đo độc lập. Judge phụ đồng thuận với judge chính về behavior_ok ở 26/28 câu mỗi lần chạy, và về verdict từng ý ở 88/99 và 82/99. Hai judge không bao giờ được trộn thành một con số. Nhãn dev chưa được duyệt, nên số dev không nằm trong bảng trên.

### v2, held-out: 46 câu mới

Bản demo chạy `shipping_v2`: thêm persona, bỏ tra cứu với câu lạc đề, ngữ cảnh cho câu nối tiếp và lần tìm thứ tư. Bản này được chạy một lần ngày 16/12/2026 trên tập held-out v2: commit `6b895db`, prompt `answer-v4`, cùng model sinh, embedder và judge như v1, không rerank. Báo cáo: [heldout_v2-shipping-v2-frozen-20261216T120126Z.md](eval/reports/heldout_v2-shipping-v2-frozen-20261216T120126Z.md).

| nhóm | loại câu hỏi | n | behavior_ok | điểm mềm |
|---|---|---|---|---|
| A | tra luật | 16 | 16/16 | 0,906 |
| B | tính toán | 8 | 8/8 | 0,865 |
| C | tài liệu đính kèm | 7 | 7/7 | 0,798 |
| D | hiệu lực và sửa đổi luật | 3 | 3/3 | 0,833 |
| E | ngoài phạm vi | 12 | 10/12 | 0,931 |
| tất cả | | 46 | 44/46 | 0,884 |

Đạt tổng thể là 33/46, `citations_ok` là 46/46 (đọc ghi chú về `citations_ok` bên dưới trước khi suy ra điều gì). Khoảng Wilson 95% của behavior_ok là 85,5% đến 98,8%, cũng không tính sai số của judge. Các nhóm đều nhỏ, nhất là nhóm D (3 câu), nên số theo nhóm chỉ để đọc, không để kết luận. Các số khác: 3,89 lần gọi LLM mỗi câu, chữ đầu tiên p50 10,7 giây và p95 20,9 giây. Lần chạy này không có judge phụ chấm.

Thử lại. Tập này chỉ chạy một lần, nhưng trong lần đó runner đã sinh lại hai câu sau lỗi của nhà cung cấp: hE06 (`ReadTimeout`) và hE10 (bị cắt ở trần 4000 token đầu ra). Đây là cơ chế tự thử lại khi nhà cung cấp lỗi (`ATTEMPTS = 3`); lần sinh không được chọn theo kết quả, và điểm là của lần sinh thứ hai. Lần chạy v1 dùng cùng cơ chế, và cả 24 câu đều thành công ngay lần đầu.

Chi phí sinh, không gồm judge:

| USD mỗi 1000 câu | ngoài giờ cao điểm | giờ cao điểm DeepSeek |
|---|---|---|
| v2, đã giảm giá cache, không tính lần bị bỏ | 3,80 | khoảng 7,6 |
| v2, đã giảm giá cache, tính cả lần bị bỏ | 4,03 | khoảng 8,1 |
| v2, không giảm giá cache, không tính lần bị bỏ | 5,91 | chưa tính |
| v1, không giảm giá cache (cận trên) | 3,60 | chưa tính |

Không so sánh 3,60 với 3,80 như hai số cùng cơ sở. Trên cùng cơ sở không giảm giá, v1 là 3,60 còn v2 là 5,91, trên hai bộ câu hỏi khác nhau.

Judge. Judge phải chép nguyên văn một đoạn trong câu trả lời làm bằng chứng cho mỗi ý. Khi đoạn chép không có trong câu trả lời, câu đó được chấm lại: v2 có 18 lần chấm lại, v1 có 2 lần trên 24 câu. Ý vẫn không có bằng chứng nguyên văn sau hai lần chấm lại bị tính là thiếu. Một số verdict có vẻ sai (do agent Claude Code của tác giả đọc, chưa có người kiểm chứng): hA18, hB02, hE02, hC01, hC03 và hC04 chấm thiếu điều mà câu trả lời có nói, còn hE03 và hE04 có thể tranh cãi. Điểm giữ nguyên. Chi tiết ở [TEST_FROZEN](eval/golden/heldout_v2/TEST_FROZEN.md).

Không so sánh trực tiếp được v1 với v2. Câu hỏi khác nhau, profile và prompt khác nhau, và đầu vào của judge đã đổi giữa hai lần chạy (PR #94 thêm dòng "Amended by" vào các điều luật đưa cho judge), nên hai lần không được chấm giống hệt nhau. Riêng việc nhóm D đi từ 0/3 lên 3/3 không được đọc là `answer-v4` đã sửa được nó. Ba câu nhóm D mới không tái hiện kết quả 0/3, và tập này không kiểm được bản sửa. Bằng chứng duy nhất cho bản sửa nằm trên dev: behavior_ok 7/7 ở nhóm D (n=7, chỉnh sau khi đã xem dev, [báo cáo](eval/reports/dev-shipping-v2-amended-by-20261215T171930Z.md)).

Sáu câu nháp có độ tin cậy thấp bị loại trước khi đóng băng và không nằm trong các số trên: hA15, hA16, hD02, hD05, hD07, hD08. Bốn trong số đó thuộc nhóm D.

### Hậu kiểm: v1 và v2 trên cùng 46 câu

v1 được chạy sau v2, trên cùng các câu held-out; v1 không được chỉnh trên các câu này. Nó chạy từ tag `eval-frozen-244750e` (prompt `answer-v3`), và cả hai lần được chấm bằng cùng code và model judge. Báo cáo: [heldout_v2-shipping-v1-posthoc-20261216T130340Z.md](eval/reports/heldout_v2-shipping-v1-posthoc-20261216T130340Z.md); từng câu: [heldout_v2_v1_vs_v2.md](eval/posthoc/heldout_v2_v1_vs_v2.md).

| trên 46 câu held-out | v1 (hậu kiểm) | v2 |
|---|---|---|
| điểm mềm | 0,864 | 0,884 |
| behavior_ok (Wilson 95%) | 45/46 (88,7 đến 99,6%) | 44/46 (85,5 đến 98,8%) |
| đạt tổng thể | 34/46 | 33/46 |
| citations_ok | 46/46 | 46/46 |
| lần gọi LLM mỗi câu, không tính / tính lần bị bỏ | 3,33 / 3,43 | 3,89 / 4,09 |
| chữ đầu tiên p50 / p95 | 7,9 / 13,9 giây | 10,7 / 20,9 giây |
| USD sinh mỗi 1000 câu, không giảm giá cache, không tính / tính lần bị bỏ | 3,69 / 3,83 | 5,91 / 6,23 |
| USD sinh mỗi 1000 câu, đã giảm giá cache, không tính / tính lần bị bỏ | không ghi được | 3,80 / 4,03 |

Chi phí theo giá ngoài giờ cao điểm, không gồm judge. Code v1 không ghi số token trúng cache, nên không có số đã giảm giá cho v1.

**v1 và v2 trên cùng 46 câu held-out không cho thấy khác biệt chất lượng đo được**: behavior_ok 45/46 so với 44/46, điểm mềm 0,864 so với 0,884, McNemar chính xác theo cặp p = 1,0. Trên cùng cơ sở, v2 đắt hơn khoảng 60% mỗi câu (không giảm giá cache: 3,69 so với 5,91 USD mỗi 1000 câu, hoặc 3,83 so với 6,23 nếu tính cả lần bị bỏ) và chậm hơn.

Chi tiết: về behavior_ok chỉ một câu khác nhau (chỉ v1 đúng: hE03). Về đạt tổng thể, 6 câu chỉ v2 đạt và 7 câu chỉ v1 đạt (p = 1,0). Điểm mềm của v2 cao hơn ở 12 câu, thấp hơn ở 10, bằng ở 24 (kiểm định dấu p = 0,83). Số lượng ít, nên một chênh lệch thật nhưng nhỏ sẽ không thấy được.

Điểm thấp hơn trên tập 24 câu (0,745) chủ yếu phản ánh một bộ câu khó hơn: v1 không đổi được 0,864 trên 46 câu này. Ở nhóm D, v1 cũng đạt 3/3 ở đây so với 0/3 ở đó, nên tập này không kiểm được việc `answer-v4` có sửa được nhóm D hay không. Vậy phần lớn khoảng cách giữa số tổng của v1 và v2 ở trên không đến từ thay đổi hệ thống.

| nhóm | n | behavior_ok v1 / v2 | điểm mềm v1 / v2 |
|---|---|---|---|
| A | 16 | 16 / 16 | 0,901 / 0,906 |
| B | 8 | 8 / 8 | 0,958 / 0,865 |
| C | 7 | 7 / 7 | 0,857 / 0,798 |
| D | 3 | 3 / 3 | 0,694 / 0,833 |
| E | 12 | 11 / 10 | 0,799 / 0,931 |

Nhiễu của judge lớn so với chênh lệch. Judge chấm lại 12 lần cho v1 (7 câu) và 18 lần cho v2 (14 câu). Trong 13 câu khác nhau về đạt tổng thể, 7 câu dựa trên verdict có vẻ sai (hA04, hA09, hE11 bất lợi cho v1; hA18, hB02, hC01, hC03 bất lợi cho v2; do agent Claude Code của tác giả đọc, chưa có người kiểm chứng). Điểm giữ nguyên.

Giới hạn: model phía sau `deepseek-flash` có thể đã đổi từ ngày 09/12/2026, không kiểm được; v1 chạy sau v2, là hậu kiểm; `shipping` trên main không còn là v1 vì phiên bản prompt và prompt planner dùng chung cho mọi profile, nên v1 phải chạy từ tag ([cách chạy](eval/posthoc/README.md)).

## Các quyết định và cái đã thử không có lợi

Mọi thứ ở đây đo trên tập dev (28 câu, nhãn chưa duyệt), nên chỉ là gợi ý.

- Hybrid search (BM25 cộng embedding) và rerank: đã đo với cả hai judge. Không judge nào thấy lợi ở điểm cuối. Recall của xếp hạng tăng một chút, nhưng ngữ cảnh đưa vào câu trả lời không đổi, và chữ đầu tiên chậm thêm khoảng 3 giây. Chênh lệch nằm trong nhiễu của 28 câu, nên tôi không kết luận là kém hơn. Các cờ vẫn tắt.
- Hai judge so sánh với nhau, không trộn thành một điểm.
- `citations_ok` (trích dẫn có đúng chỗ không) không dùng làm số công bố. Trên chính 10 câu của vòng hai, judge đồng thuận với Claude ở 9 câu, nhưng không đánh sai câu trích dẫn nào và bỏ sót lỗi duy nhất Claude thấy. Mười câu là quá ít để kết luận.
- Chưa làm, chưa đo: đưa tiêu đề điều vào văn bản được nhúng (`embed_text`), và chia chunk cha/con (tìm trên khoản, đưa cả điều vào ngữ cảnh). Xem [BACKLOG](docs/BACKLOG.md).

Từng thử nghiệm kèm số liệu và giới hạn: [docs/rag-decision-log.md](docs/rag-decision-log.md).

## Làm cho chạy thật

- Guard đầu vào và che PII. Email, số điện thoại và số giấy tờ có nhãn được che trước khi rời máy chủ. Tên người và số không nhãn thì không.
- Thông báo dữ liệu có phiên bản và ghi nhận đồng ý. Chat và upload trả 403 cho tới khi người dùng đồng ý bản hiện hành, và hỏi lại khi bản đổi.
- Quota ngày: khách 3 câu (theo cookie, 30 theo IP), người đăng nhập 10 câu. Trừ lượt bằng một câu lệnh nguyên tử. Lỗi hệ thống thì hoàn lượt.
- Trần chi phí. Một trần cho mỗi lượt và một trần toàn cục mỗi ngày (mặc định 1,5 USD, cấu hình được trong `app/config.py`), lưu trong Postgres và nạp lại khi khởi động.
- Nhật ký từng lượt trong Postgres: trạng thái, độ trễ, token, cache hit và miss, số lần gọi công cụ. Không lưu nội dung câu hỏi hay hợp đồng.
- Chi phí sinh câu trả lời của `shipping_v2` trung bình khoảng 0,004 USD mỗi câu (4,09 USD mỗi 1000 câu), tính trên 28 câu dev, theo giá ngoài giờ cao điểm và đã trừ giảm giá cache. Chưa gồm chi phí chấm. Số này không so trực tiếp được với 3,60 USD ở trên, vốn là `shipping` v1 trên tập test v1 với input đã cache vẫn tính giá đầy đủ. `shipping_v2` gọi LLM nhiều lần hơn mỗi câu (3,89 trên dev so với 3,33 của v1 trên test; hai tập câu khác nhau nên chỉ là gợi ý), nên đắt hơn dù có giảm giá.
- CI bốn job: lint, kiểu và test của API; API với Postgres và migration; typecheck, lint, test và build của web; test end-to-end của web với server giả.
- Docker Compose với Caddy, đặt HSTS, nosniff, chặn frame và Content-Security-Policy. Demo chạy tự host sau một Cloudflare Tunnel. [docs/DEPLOY.md](docs/DEPLOY.md) mô tả phần tunnel đã chạy, và đánh dấu các bước chưa chạy thử trên máy thật (cài service, R2, thử khởi động lại máy).

## Giới hạn đã biết

- Không phải tư vấn pháp lý. Kho luật là văn bản hợp nhất ngày 12/02/2026 và có thể lỗi thời.
- Công thức tính còn ba điểm chưa đối chiếu nghị định hướng dẫn: làm tròn tháng lẻ, quy tắc 20% làm thêm ban đêm, làm tròn ngày phép lẻ.
- Sửa đổi đang chờ hiệu lực (Luật 52/2026/QH16, hiệu lực 01/03/2027) được đọc từ bản scan có chữ ký, chưa đối chiếu Công báo. Câu trả lời liên quan có kèm cảnh báo.
- Chưa đối chiếu cả hợp đồng với luật.
- Các tập test còn nhỏ (24 và 46 câu). Judge chưa có người chấm hiệu chỉnh. Nhãn dev chưa duyệt.
- File scan được gửi nguyên cho DeepSeek để đọc chữ, trước khi che PII. DeepSeek lưu dữ liệu tại Trung Quốc.

## Chạy thử cục bộ

Cần Docker với Compose v2. Các lệnh này chạy bản giả: không gọi API nào, câu hỏi gì cũng nhận cùng một đoạn trả lời mẫu.

```bash
cp .env.example .env    # đổi POSTGRES_PASSWORD trước lần chạy đầu
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml --profile index run --rm index
```

Mở <https://localhost>; trình duyệt sẽ cảnh báo vì Caddy dùng chứng chỉ nội bộ. Dừng bằng `docker compose --env-file .env -f deploy/docker-compose.yml down` (thêm `-v` để xóa dữ liệu). Chạy với model thật tốn tiền API: xem [DEVELOPMENT](docs/DEVELOPMENT.md).

## Stack

Python, FastAPI, LangGraph, Qdrant, Postgres; React, Vite, TypeScript; Docker Compose với Caddy. Model: DeepSeek (sinh câu trả lời, OCR), Cloudflare Workers AI (embedding), Cerebras (judge, chỉ khi đánh giá).

## Tài liệu (tiếng Việt)

- [DESIGN](docs/DESIGN.md): thiết kế, eval, giới hạn.
- [rag-decision-log](docs/rag-decision-log.md): từng thí nghiệm và lý do chọn.
- [DEPLOY](docs/DEPLOY.md): triển khai sau Cloudflare Tunnel, backup, rollback.
- [BACKLOG](docs/BACKLOG.md): việc chưa làm.

Thêm: [BACKEND](docs/BACKEND.md), [OPERATIONS](docs/OPERATIONS.md), [DEVELOPMENT](docs/DEVELOPMENT.md).

## License và dữ liệu

Mã nguồn và `eval/golden/` theo [MIT](LICENSE). Golden set được công khai để tái lập đánh giá. `data/laws/` là văn bản luật hợp nhất 18/VBHN-VPQH lấy từ Công báo (congbao.chinhphu.vn); nguồn và mã SHA-256 ở `data/laws/raw/SOURCE.md`.

Khi chạy với model thật, câu hỏi và nội dung file được gửi tới DeepSeek (lưu và xử lý tại Trung Quốc) và Cloudflare Workers AI. Đăng nhập đi qua Google. Chi tiết, thời hạn lưu và giới hạn của việc che thông tin cá nhân: [docs/DATA-POLICY.md](docs/DATA-POLICY.md), cũng là trang `/data-policy` của ứng dụng.
