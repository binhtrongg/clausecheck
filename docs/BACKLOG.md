# DESIGN FOLLOWUP: các mục còn thiếu và việc còn nợ

Ngày lập: 09/12/2026. Đi kèm `docs/DESIGN.md` (bản nháp 7) và `docs/BACKEND.md`.
Trạng thái chung: **chưa chốt cắt hay làm** mục nào ở phần B và C. Quyết định cuối vào tối 10/12, sau khi chạy dev xong (xem mục E).

Quy ước: **[Bắt buộc]** làm chắc chắn; **[Chưa chốt]** làm hay không tùy số liệu, tiền và giờ; **[Đã chốt]** đã quyết.

---

## Cập nhật 10/12/2026

- **Đã xong:** D1 (prompt và markdown), D2 (hệ số ước lượng), D3 (profile `shipping`), D5 (dev và test đóng băng, mỗi thứ như kế hoạch), D6 (DESIGN bản 8, README, CLAUDE.md), B9 (planner đã đo, không chọn).
- **Chưa làm, chưa chốt:** B1 đến B8, B10, C1 đến C3, C5, ảnh hoặc GIF cho README, phần F. D4 (chạy thử tay) không được ghi nhận ở đây.
- **Việc mới:** đưa `amended_by` vào prompt trả lời (DESIGN mục 12.3).
- Phần dưới là bản lập ngày 09/12, giữ làm lịch sử.

## A. Hiện trạng ngày 09/12 (main 23b247a, CI xanh)

Đã có và chạy:
- Backend: Google OAuth, khách và người dùng, quota, hạn mức chi phí ngày, hội thoại lưu Postgres, phản hồi, rate limit, Caddy, compose, `/health/ready`.
- Frontend: chat, SSE streaming, bảng trích dẫn, xử lý lỗi và quota, test e2e.
- Pipeline AI: guard luật và che PII (bật), agentic (tắt mặc định), công cụ tính (tắt), `pending_amendments` (tắt), planner (đã xây, tắt, chưa đo), streaming (bật), kiểm tra trích dẫn kèm đoạn lưu ý cuối, đính kèm chế độ `direct`.
- Hợp đồng API kiểm cả với server thật; 789 test API qua.
- Chạy thử đầu tiên với DeepSeek thật: bật agentic tìm đủ Điều 42 và 47 mà đường thường bỏ sót.

Ngân sách: DeepSeek còn khoảng 1,3 USD. Cerebras (judge) có credit riêng.

---

## B. Phần thiết kế có nhưng chưa xây

| # | Mục | Tham chiếu DESIGN | Công sức | Tốn tiền API | Trạng thái |
|---|---|---|---|---|---|
| B1 | `check_contract` (rà hợp đồng từng điều khoản, chạy song song) | 8.2 | vừa đến lớn | có, mỗi lần chạy thử | [Chưa chốt] |
| B2 | Chế độ `rag` và `search_attachment` (PR 4b) | 3.4, 5.2, 9 | vừa | ít | [Chưa chốt]; số đo cho thấy chưa cần |
| B3 | Đo ba chế độ `direct`/`rag`/`auto` trong eval | 9 | nhỏ, phụ thuộc B2 | có | [Chưa chốt], đi theo B2 |
| B4 | Quét PII rò rỉ và lộ system prompt trên câu trả lời đang stream (cửa sổ trượt) | 10.3 | nhỏ | không | [Chưa chốt], nên làm |
| B5 | Router theo `intent` (hiện mới chặn công cụ theo `intent`) | 3.3 | vừa | không | [Chưa chốt], giá trị thấp |
| B6 | Langfuse qua `EventSink` | 2, 3.3, 10 | nhỏ đến vừa | không | [Chưa chốt] |
| B7 | Sub-agent (`subagent_research`) | 8.1 | lớn | có | [Chưa chốt], nghiêng về không |
| B8 | `web_search` | 3.3 | vừa | có | [Chưa chốt], nghiêng về không |
| B9 | Planner: đo và quyết định bật | 3.3 | nhỏ về công, tốn tiền | khoảng 0,5-0,7 USD | [Chưa chốt]; đang chờ tiền |
| B10 | Cache câu trả lời cho câu hỏi gợi ý | 11 | nhỏ | không | [Chưa chốt]; chỉ có ý nghĩa khi có người dùng thật |

Ghi chú về B1: chế độ `direct` đã cho phép người dùng tải hợp đồng lên và hỏi "có điều khoản nào trái luật không". `check_contract` thêm báo cáo có cấu trúc theo điều khoản, chạy song song và giao diện hiển thị từng điều khoản đang kiểm tra. Đây là tính năng demo mạnh nhất trong danh sách nhưng cạnh tranh trực tiếp với tiền dành cho eval.

Ghi chú về B2: đếm token năm tài liệu mẫu cho thấy mỗi file chỉ dùng khoảng 1 đến 2% ngưỡng `direct` (30.000 token). Hạn chế: tài liệu mẫu là file giả khoảng một trang, đếm token dùng ước lượng ký tự chia hệ số (chưa phải bộ đếm thật), chưa thử hợp đồng thật dài. File vượt ngưỡng hiện nhận 422.

---

## C. Việc kỹ thuật bổ sung (đề xuất, để dự án có chiều sâu hơn)

| # | Việc | Giá trị | Công sức | Tốn tiền | Trạng thái |
|---|---|---|---|---|---|
| C1 | **Phát lại truy vấn agent cho hybrid (BM25 + RRF) và rerank**, chỉ đo recall. Dữ liệu thô ở nhánh cục bộ `feat/agentic-search`. Trả lời câu hỏi "rerank/BM25 có giúp khi truy vấn dùng từ vựng của luật không". Chỉ trên tập dev, giới hạn thời gian nửa buổi | cao (truy hồi có đo) | vừa | gần như không (hạn mức neurons Cloudflare) | [Chưa chốt] |
| C2 | **Đo độ trễ và tải**: thời gian đến chữ đầu tiên, p50/p95, vài chục luồng SSE đồng thời, dùng LLM giả | cao cho vị trí backend | nhỏ đến vừa | không | [Chưa chốt] |
| C3 | **Biểu đồ chất lượng so với chi phí và độ trễ** giữa dense, `plan-v0/v1/v2`, trần 3 và 4, đường oracle (từ số đã có) | cao | nhỏ | không | [Chưa chốt], nên làm |
| C4 | **Mục "Kỹ thuật đáng chú ý" trong README**: đệm đuôi placeholder khi stream, quota nguyên tử có hoàn lượt, khóa hội thoại có thời hạn (lease), test quét import giữ ports-and-adapters, test hợp đồng với server thật, SSE theo khối và reducer, đóng băng test bằng SHA-256 | cao (hiện đang ẩn) | nhỏ | không | [Chưa chốt], nên làm |
| C5 | Ảnh chụp trang Langfuse trace (nếu làm B6) | trung bình | nhỏ | không | phụ thuộc B6 |

---

## D. Việc bắt buộc (đã chốt) và các lỗi đã biết cần sửa

### D1. Đợt sửa prompt và frontend [Bắt buộc]
- Cho phép markdown giới hạn: đậm, nghiêng, danh sách ngắn. Cấm tiêu đề lớn, bảng, ảnh, liên kết, HTML.
- FE render bằng `react-markdown` cấu hình an toàn (không HTML thô, không ảnh, liên kết `rel="noopener noreferrer"`); xử lý markdown dở dang khi đang stream (ví dụ `**` chưa đóng); ký hiệu trích dẫn `[Điều 36, khoản 2]` hiển thị nguyên.
- Đổi cách xưng hô sang "bạn" hoặc không xưng hô (hiện tự đoán "anh" từ tên).
- Tách thông điệp từ chối vì ý đồ vi phạm khỏi nhãn "không đủ căn cứ"; nên kèm chuyển hướng (quyền của người lao động).
- FE: hiển thị trạng thái phản hồi đã gửi từ `Message.feedback`.

### D2. Chi phí luồng đứt [Bắt buộc, nhỏ]
- Hệ số `llm_chars_per_token` đang 3,0, có thể thấp cho tiếng Việt có dấu (khả năng 2,0 đến 2,5). Tạm đặt 2,3; đối chiếu bằng số thật và số ước lượng trong log khi chạy thử.

### D3. Cấu hình giao hàng [Bắt buộc]
Ứng viên: `agentic` + `calc_tools` + `pending_amendments` + `input_guard` + `pii_masking` + `streaming` bật; planner, rerank, BM25 tắt.
- Lý do: nhóm B (tính toán: 6 dev, 4 test) và nhóm D (hiệu lực: 2 dev, 3 test) sẽ bị đo thấp oan nếu `calc_tools` và `pending_amendments` còn tắt.
- Chưa thấy báo cáo nào đo hai cờ này. Phải chạy dev kiểm tra trước khi chốt.
- Mọi lần đo mới chạy trên đường streaming (PR 8). Số đo cũ (dense, v0, v1, v2, trần 4) đo trên đường không streaming nên không so sánh trực tiếp.

### D4. Chạy thử toàn hệ thống (bạn làm tay) [Bắt buộc]
- Hoàn tất các câu guardrail: câu 4 (số tiền bị che nhầm?), câu 6 và 7 (tiêm lệnh), câu 8 (cam kết chắc thắng), câu 10 (rác, đầu vào rất dài).
- Khôi phục placeholder: hỏi "nhắc lại số điện thoại và email tôi đã cung cấp"; không được lộ `[PHONE_1]`.
- Đăng nhập Google thật (cần client id và secret trong `.env`), tải file lên, hỏi về file, người dùng thứ hai không thấy file của người thứ nhất.
- Giới hạn khách (3 câu) và thông báo giờ reset; một câu tính toán với `calc_tools` bật; một hợp đồng thật dài (đã che) để xem có vượt ngưỡng 422 không; Qdrant tắt thì hệ thống phản ứng ra sao; giao diện trên điện thoại.
- Đối chiếu với văn bản hợp nhất: Điều 42 (khoản 5, 6), Điều 47 (khoản 1, 3), Điều 188 (hòa giải bắt buộc đối với tranh chấp tiền lương, có thể bị bỏ sót trong câu trả lời về nợ lương).
- Báo chi phí thật mỗi câu agentic từ ledger.

### D5. Chạy eval [Bắt buộc]
- Dev: một lần trên cấu hình giao hàng, có trần chi phí cứng (gợi ý khoảng 0,4 USD); in ước lượng chi phí trước khi chạy; lưu kết quả từng câu để chấm lại bằng Cerebras không phải sinh lại.
- Test đóng băng: chỉ một lần, sau khi chốt cấu hình; trần chi phí khoảng 0,4 USD.
- Cách tiết kiệm: tách đo truy hồi (không cần DeepSeek) khỏi đo câu trả lời; cache theo (câu hỏi, mã băm cấu hình, mã băm kho luật); giữ phần đầu prompt cố định để tận dụng bộ nhớ đệm ngữ cảnh của DeepSeek; một lượt, nhiệt độ thấp; thu hẹp dev xuống nhóm đại diện cho kiểm tra hồi quy.

### D6. Cập nhật DESIGN bản 8 và README [Bắt buộc]
Các chỗ lỗi thời hoặc thiếu trong DESIGN bản 7:
- Mục 12.2 ghi "che PII chưa được xây" (thực tế đã xây và bật).
- Mục 15 vẫn liệt kê backend và FE là việc còn lại.
- Mục 6.4 và 9 nhắc 22 câu dev trong khi bộ dev là 26; thiếu hàng số đo cho cấu hình giao hàng.
- Mục 2, 3.3 và 10 nhắc Langfuse như thể đã có; ghi rõ trạng thái.
- Các mục 3.4, 5.2, 9, 8.2 hứa `rag`, ba chế độ đo, `check_contract`; cập nhật theo quyết định B1 đến B3.
- Thiếu: quyết định markdown, xưng hô, phân loại thông điệp từ chối, mục hạn chế đã biết (xem E), bảng cấu hình giao hàng.
- README: bảng thí nghiệm, caveat trung thực, cách đổi cấu hình, ảnh chụp hoặc GIF, mục "Kỹ thuật đáng chú ý" (C4), biểu đồ (C3).
- Cập nhật `.claude/CLAUDE.md`: danh sách ports, thứ tự, "DESIGN.md và BACKEND.md là nguồn sự thật" (trạng thái merge của phiên docs chưa xác nhận).

Cách ghi trung thực cho các thí nghiệm "không giúp":
- Rerank và BM25: viết "trong thiết lập này (câu hỏi gốc, `bge-reranker-base`, 22 câu dev) chưa thấy cải thiện; chưa thử trên truy vấn do agent sinh". Không viết "không giúp" một cách chung chung. Lý do: lệch từ vựng giữa câu hỏi và điều luật làm giới hạn danh sách ứng viên mà rerank chỉ xếp lại; reranker đa ngôn ngữ cỡ nhỏ không đại diện mọi reranker; tập dev nhỏ.
- Rewrite: hình thức khác nằm trong planner (đã xây, tắt, chưa đo).

---

## E. Hạn chế đã biết (đưa vào README, mục "Hạn chế")

1. Tên người không bị che nếu đứng trong câu văn (bộ che dựa quy tắc và nhãn).
2. OCR ảnh bằng DeepSeek nhận ảnh gốc nên thông tin cá nhân tới nhà cung cấp trước khi che; chưa chốt phương án (DESIGN mục 13 câu 14).
3. Chính sách lưu và dùng dữ liệu của DeepSeek và Cloudflare chưa đọc; phải đọc trước khi có người dùng thật và nêu rõ trên giao diện.
4. Quét PII rò rỉ và lộ prompt trong câu trả lời streaming chưa làm (B4).
5. Hệ số ký tự mỗi token chưa đối chiếu với bộ đếm token của DeepSeek; chi phí luồng đứt là ước lượng.
6. Số đo trên dev là lạc quan (thiết kế đã nhìn danh sách điều hụt, tập nhỏ, nhãn chưa duyệt); judge được hiệu chỉnh theo bản chấm của Claude, không có chấm tay; mô hình nhớ số điều từ kiến thức sẵn có.
7. Số đo trước PR 8 đo trên đường không streaming nên không so sánh trực tiếp với cấu hình giao hàng.
8. Tài liệu đính kèm mẫu là tài liệu giả ngắn; file rất dài nhận 422; chưa có OCR ảnh chụp thật được đo.
9. Giới hạn tốc độ nằm trong bộ nhớ, chỉ đúng cho một tiến trình (ghi chú mở rộng nhiều tiến trình).
10. Nhãn "không phải tư vấn pháp lý" luôn hiển thị; câu trả lời có thể sai hoặc lỗi thời; luật hợp nhất chốt ngày 12/02/2026.

---

## F. Việc cuối (trước khi gửi hồ sơ)

- Dọn lịch sử main trước khi công khai repo; kiểm tra không còn bí mật, URL nguồn diễn đàn, thư mục `private/`.
- Kiểm tra điều khoản phân phối lại văn bản luật; nguồn tải văn bản hợp nhất.
- Thử demo từ điện thoại, mạng khác, và sau vài giờ không ai dùng.
- Có ảnh chụp hoặc GIF dự phòng trong README; lệnh `docker compose up` chạy được từ repo sạch.
- CV và LinkedIn: chờ CV hiện tại và vị trí mục tiêu của bạn.
- Tùy chọn: deploy VPS và tên miền (Google OAuth production cần domain HTTPS và chuyển màn hình đồng ý sang production).

---

## G. Quy tắc quyết định và mốc thời gian

Thứ tự: **bắt buộc (D) trước, rẻ và nên làm (B4, C1 đến C4) kế tiếp, đắt hoặc chưa chốt (B1, B2, B6, B9) cuối.**

| Mốc | Việc |
|---|---|
| 09/12 (hôm nay) | Chạy thử và gom lỗi (D4); gửi đợt sửa prompt và FE (D1, D2); quyết định có làm C1, C2, B4, B6 song song không |
| 10/12 | Chạy dev trên cấu hình giao hàng có trần chi phí (D3, D5). **Tối 10/12: chốt B1, B2, B9** dựa vào tiền còn lại, kết quả dev và số giờ |
| 11/12 | Chạy test đóng băng một lần; cập nhật DESIGN bản 8 và README (D6) |
| 12/12 | Dọn repo, ảnh chụp hoặc GIF, CV và LinkedIn |
| từ 13/12 | Gửi hồ sơ |

Quy tắc cắt khi kẹt: cắt thứ **chưa xây** hoặc **không cần cho demo** (B1, B2, B5, B7, B8, B10, deploy VPS); **không cắt** thứ làm số liệu đáng tin (D3, D5, D6, E).
Nếu `check_contract` hoặc `rag` bị cắt, ghi trong DESIGN và README là "đã thiết kế, không xây" kèm lý do, không để tài liệu hứa thứ không có.

---

## H. Có thể làm tiếp (truy hồi)

- Thử đưa tiêu đề điều và câu dẫn đầu vào `embed_text`. Đổi `embed_text` thì phải nạp lại chỉ mục.
- Thử parent-child chunking: tìm trên khoản, đưa cả điều vào ngữ cảnh.
- Đo `xref_agentic` (model có gọi `read_articles` đúng lúc không) và trần 4 theo kế hoạch trong [nhật ký quyết định](rag-decision-log.md).
- Trần 30.000 token của bước lập kế hoạch chỉ được kiểm giữa các vòng nên bị vượt (smoke test 12/2026, câu cắt giảm 8 tháng: khoảng 37,9k). Hoãn.
- Model đọc lại bằng `read_articles` điều đã có trong kết quả `search_law` (smoke test 12/2026: Điều 48). Hoãn.
- Nới quy tắc từ chối của `read_articles`: cho đọc điều có thật trong kho dù chưa xuất hiện trong kết quả tìm của câu hiện tại. Lần thử `user_article_hint` (12/2026) thấy model gọi `read_articles(35, 36)` cho điều người dùng nêu, bị từ chối và mất một vòng.
- Mở rộng bộ câu thử cho `user_article_hint` (`eval/runners/article_hint_trial.py`, nay chỉ 4 câu) với các cách nói mơ hồ như "Hợp đồng của em, điều 5 ghi…", "điều 5 trong giấy cam kết", và chạy nhiều lượt hơn, vì cờ đã bật ở `shipping_v2` mà chưa có số đo chất lượng.
- `citations.py` không tách dạng nhóm thành từng citation, FE chỉ hiện chip khi điều đó cũng được trích dạng đơn. Làm khi smoke test cho thấy dạng nhóm xuất hiện thường xuyên.

---

## K. Giao diện: tệp đính kèm sau khi tải lại hội thoại

Chưa chốt làm hay bỏ. Hiện tin có đính kèm chỉ hiện tên, ảnh và dung lượng ở phiên đang mở (giữ bằng blob URL trong state). Sau khi tải lại hoặc mở lại hội thoại thì tin cũ không còn thấy tệp nào, vì `Message` trong API không có thông tin đính kèm.

- Cần một PR backend nhỏ thêm metadata đính kèm vào `Message`: chỉ tên, loại, dung lượng, không chứa nội dung file. Với tin cũ, giao diện chỉ hiện những gì có sẵn; thẻ "file không còn lưu" đã có trong `MessageAttachments` và dùng khi `previewUrl` là null.
- Nối tin với tệp cần liên kết tài liệu với tin nhắn (hiện `DocumentRecord` không có `message_id`), cùng cần cho việc xóa theo hội thoại ở mục J.

- Tăng `NOTICE_VERSION` (`contract/notice.py`) khi đổi chữ của chính thông báo đồng ý, hoặc khi đã có người dùng cũ. Quyết định 12/2026 (PR #84): chưa tăng, vì chưa có người dùng thật và thông báo không mô tả thời hạn lưu. 16/12/2026: tăng lên `2026-12-16` trước khi deploy, vì trang `/data-policy` nay nói tên file được giữ cùng tin nhắn (thay đổi về bản chất, xem [DEPLOY](DEPLOY.md) mục 8); chữ của thông báo không đổi.

---

## I. Eval: giữ câu trả lời đã sinh để chấm lại

Chưa làm. Mục đích: đổi judge thì chấm lại được mà không sinh lại bằng DeepSeek.

- Hiện trạng: `shipping_run` và `shipping_test_run` có ghi câu trả lời (`.json`, `.jsonl`) vào `eval/reports/`, nhưng các file này bị gitignore nên chỉ nằm ở checkout đã chạy. Xóa checkout hoặc worktree đó là mất, rồi muốn chấm lại phải sinh lại. Câu trả lời `dev-answers-*` và `dev-oracle-*` thì đã được git theo dõi.
- Đề xuất: runner luôn lưu câu trả lời ở một nơi bền (git theo dõi, hoặc kho riêng ngoài checkout nếu không muốn đưa vào repo), kèm commit và cấu hình sinh (đã có trong `config` của báo cáo) và mã judge của lần chấm đầu.
- Trước khi đưa vào git: kiểm câu trả lời không chứa dữ liệu riêng hoặc nội dung file đính kèm.

---

## J. Lưu file đính kèm: việc tiếp theo

Chưa chốt làm hay bỏ. Nền là `S3FileStore` sau cờ `CLAUSECHECK_FILE_STORE=s3`; mặc định vẫn là `local`.

- Xóa file theo conversation và theo tài khoản: thêm `delete_prefix` vào cổng `FileStore` (key đã bắt đầu bằng `users/<user_id>/`). Cần thêm liên kết giữa tài liệu và hội thoại, và chức năng xóa tài khoản, hiện chưa có. Đến lúc đó file chỉ biến mất nhờ hết hạn 24 giờ và lifecycle rule của bucket.
- Lỗi của kho file lúc đọc file đính kèm (chat) hiện thành 500 `internal_error`; đổi sang 503. Job dọn xóa bản ghi DB trước rồi mới xóa file, nên lỗi kho để sót file; lifecycle rule 2 ngày là lưới an toàn.
- Presigned download, khi giao diện cần mở file gốc.
- Presigned upload. Cần kiểm trước R2 có giới hạn được kích thước object trong URL ký hay không, vì giới hạn 10 MB hiện kiểm ở server.

## L. Vận hành máy demo (chưa làm)

Ghi lại sau lần deploy `079583d` ngày 17/12/2026. Lệnh vận hành ở [OPERATIONS](OPERATIONS.md).

- **Sao lưu Postgres hằng ngày, giữ 7 bản, trên máy demo.** Lúc deploy không tìm thấy bản sao lưu hay tác vụ sao lưu nào. Cần một tác vụ Task Scheduler chạy `pg_dump -Fc` trong container rồi `docker cp` ra ngoài (không chuyển hướng nhị phân qua PowerShell), kiểm bằng `pg_restore -l`, xóa bản cũ hơn 7 bản. Bản dump chứa hội thoại người dùng: để ở máy demo, không chép sang máy khác khi chưa mã hóa.
- **Docker Desktop tự chạy sau khi máy khởi động lại.** Hiện `AutoStart=False` và chưa bật tự đăng nhập, nên sau khi khởi động lại demo nhiều khả năng không tự lên; watchdog chỉ chạy trong phiên đã đăng nhập. Windows Update được phép khởi động lại ngoài giờ hoạt động (8 đến 17 giờ Pacific, tức khoảng 08:00 đến 23:00 giờ Việt Nam là ngoài giờ đó). Chọn một cách: bật AutoStart kèm tự đăng nhập, hoặc tác vụ chạy lúc khởi động; rồi thử khởi động lại máy để xác nhận.

## M. Giảm TTFT của planner: các hướng còn lại (sau đo plan_once, 17/12/2026)

Kết quả và lý do giữ tắt nằm ở `docs/rag-decision-log.md`, mục `plan_once`. Mã đã đo chỉ có trên tag `plan-once-measured-20261217`, không merge.

- **Fast path có tín hiệu tốt hơn.** `plan_once` dùng quy tắc đếm (số lượt tìm, số điều tìm được, có đính kèm) để quyết định có cần lượt 2 không. Quy tắc này bỏ sót nhiều câu cần lượt 2 và làm mất độ phủ ở một số câu. Hướng: dùng tín hiệu từ chính kết quả lượt 1 (ví dụ điều được trích có đủ căn cứ không) thay vì đếm; đo bằng cổng độ phủ trước khi chạy đủ tập.
- **Planner nhanh hơn, cân nhắc chính sách dữ liệu.** Đổi sang model planner nhanh hơn hoặc nhà cung cấp khác là quyết định về chính sách dữ liệu (câu hỏi của người dùng sẽ đi tới bên nào), không chỉ là quyết định kỹ thuật. Không thêm nhà cung cấp khi chưa có quyết định của chủ dự án.
- **Đo lại R với judge.** R (đối chứng `planner_round_cap_2`) cho p50 nhanh hơn A 1,19 s, p95 nhanh hơn 6,6 s, và rẻ hơn, nhưng mới đo một lượt, chưa chấm judge, và trung vị hiệu theo cặp 1,08 s (trượt tiêu chí 1b). Chỉ đáng làm nếu có lý do mới.

**Chưa chốt:**
- Có chạy lại A cùng đêm để kiểm sai lệch giờ đo hay không (ước tính 0,16 USD).
- Có chấm judge lần hai để kiểm q402 có phải nhiễu judge không.
- Có đóng PR #101 hay giữ làm tham chiếu (hiện giữ làm tham chiếu, không merge).
- Có xóa worktree `planner-plan-once` hay không. Chủ dự án nói: không xóa cho đến khi được cho phép.

## N. Điều 122 bị cắt trong kho Qdrant (phát hiện 17/12/2026)

- Văn bản đã phân tích (`data/laws/parsed/articles.jsonl`) đủ: khoản 1 có điểm a đến d, khoản 4 có điểm a đến d. Vì vậy lỗi nằm ở bước nạp hoặc chia đoạn vào Qdrant, không nằm ở file nguồn.
- Kho Qdrant (`apps/api` nạp từ cùng file) cần kiểm: xem Điều 122 có đủ mọi khoản và điểm khi nạp không. Nếu thiếu, các câu hỏi về kỷ luật (ví dụ thời hạn xử lý, trình tự) sẽ mất căn cứ.
- Việc cần làm: so `chunks.jsonl` và điểm truy hồi với văn bản gốc; sửa nguyên nhân nạp dữ liệu, rồi thêm test chống mất nội dung cho bước chia đoạn.
- **Không sửa trong nhánh `feat/planner-plan-once`.** Nhãn q402 và q410 không dựa vào Điều 122 nên không ảnh hưởng tập dev đóng băng.
