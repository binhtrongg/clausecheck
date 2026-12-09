# Hợp đồng API và server giả

Chạy (trong `apps/api`):

```
uv run uvicorn contract.mock.app:app --port 8000
```

`pnpm dev` trong `apps/web` đã chuyển `/api` tới cổng này. Dữ liệu chỉ nằm trong bộ nhớ.

## Khách hay người đăng nhập

- Mặc định là khách.
- Đăng nhập giả: mở `/api/auth/google/login` (đặt cookie `mock_session=user`); `POST /api/auth/logout` để thoát.
- Hoặc gửi header `X-Mock-User: user` hay `X-Mock-User: guest`. Header thắng cookie và chỉ có ở server giả.

## Kịch bản chat

Chọn bằng nội dung câu hỏi; câu khác bất kỳ chạy như `mock:answer`.

| Câu hỏi | Diễn biến | Lượt | Tin lưu lại | Fixture |
|---|---|---|---|---|
| `mock:answer` | tìm, trả lời, trích dẫn Điều 25 | trừ | `complete` | `answer.sse` |
| `mock:tools` | `subagent` chứa `tool_call` | trừ | `complete` | `tools.sse` |
| `mock:long` | luồng dài vài giây, có `ping` | trừ | `complete` | `long.sse` |
| `mock:upstream` | lỗi sau khi đã có chữ | trừ rồi hoàn | `partial` | `upstream.sse` |
| `mock:budget` | hết ngân sách | trừ rồi hoàn | `error` | `budget.sse` |
| `mock:quota` | hết lượt | không trừ | không lưu | `quota.sse` |
| `mock:blocked` | guard chặn | trừ | không lưu | `blocked.sse` |
| `mock:busy` | HTTP 409 `conversation_busy`, không mở stream | | | không có |
| `mock:ratelimit` | HTTP 429 `rate_limited` kèm `Retry-After: 30`, không mở stream | | | không có |

## Tài liệu đính kèm

Cần là người đăng nhập. `POST /api/upload` trả `pending`; gọi `GET /api/docs/{doc_id}` vài lần thì thành `ready`, hoặc `failed` nếu tên file chứa `fail`.

Lỗi tải tệp mà server giả tạo được:

| Cách gây | Phản hồi |
|---|---|
| gửi khi là khách | 401 `unauthorized` |
| kiểu khác `application/pdf`, `image/jpeg`, `image/png` | 415 `unsupported_file` |
| tên file chứa `toolarge` (hoặc thật sự trên 10 MB) | 413 `payload_too_large` |
| gửi lần thứ 6 (hết 5 lượt) | 429 `quota_exceeded` kèm `Retry-After` là số giây thật tới 00:00 UTC, lúc lượt reset |

### Lỗi của chat có tài liệu đính kèm

Thân lỗi chỉ có `code` và `request_id`; chuỗi tiếng Việt do FE chọn theo mã.

| HTTP | `code` | Khi nào | Chuỗi FE hiển thị |
|---|---|---|---|
| 404 | `not_found` | `doc_id` không có hoặc không phải của mình | "Không tìm thấy tài liệu." |
| 409 | `document_not_ready` | tài liệu còn `pending` hoặc đã `failed` | "Tài liệu chưa xử lý xong." |
| 422 | `invalid_request` | tổng chữ của tài liệu vượt trần chế độ `direct` | "Tài liệu quá dài để hỏi trực tiếp. Hãy chọn tài liệu ngắn hơn." |

Hiện trường hợp 422 dùng chung `invalid_request` với các lỗi định dạng khác. Mã riêng `attachments_too_large` chưa có trong `ApiErrorCode`: thêm nó là đổi hợp đồng và phải sinh lại kiểu ở `apps/web`, nên để bước sau khi FE sẵn sàng. Từ đó FE chọn chuỗi theo mã mà không phải đoán từ ngữ cảnh. Thông báo cố định nằm ở `ATTACHMENTS_TOO_LARGE_MESSAGE` trong `app/upload/errors.py` và chỉ dùng cho log.

## Fixture SSE

`fixtures/*.sse` đúng định dạng trên đường truyền (CRLF, `id` bằng `seq`, `ping` là comment), dùng để test reducer. Sinh lại: `uv run python -m contract.record`.

## Đăng nhập Google: callback lỗi

`GET /api/auth/google/callback` luôn trả 302 (đây là điều hướng của trình duyệt, không phải JSON). Khi thất bại nó chuyển về trang chủ với `?login_error=state` (state hoặc cookie đăng nhập sai, hết hạn) hoặc `?login_error=provider` (Google từ chối). FE xử lý hai giá trị này.

## Retry-After

Mọi phản hồi HTTP 429 (`rate_limited`, và `quota_exceeded` ở upload) mang header `Retry-After`: số giây nguyên, tối thiểu 1, sau đó mới nên gửi lại. OpenAPI khai header này cho từng 429. Với `rate_limited` đó là thời gian còn lại của cửa sổ một phút; `quota_exceeded` trong stream chat không phải HTTP 429 nên không có header (lượt reset lúc 00:00 UTC).

## Feedback

`POST /api/feedback` nhận `run_id`, `value` và `note` (tùy chọn, tối đa 500 ký tự), trả 204. Lượt không phải của người gọi hoặc không tồn tại là 404 `not_found`; thân yêu cầu sai là 422.

`GET /api/conversations/{id}` trả mỗi tin kèm `feedback`: `"up"`, `"down"` hoặc `null`, là đánh giá người gọi đã gửi cho lượt đó (cùng giá trị với `POST /api/feedback`), để mở lại hội thoại biết câu trả lời nào đã đánh giá. Chỉ tin trợ lý có giá trị; tin người dùng luôn `null`. Gửi lại thì thay giá trị cũ. FE hiển thị 👍 cho `up` và 👎 cho `down`.

## Kiểm tra Origin (403)

Mọi endpoint ghi (`POST` và `DELETE`: chat, upload, feedback, logout, xóa hội thoại) có thể trả 403 `forbidden` khi header `Origin` có mặt mà không nằm trong danh sách cho phép. Không có `Origin` thì qua. Server giả tạo lỗi này khi `Origin: https://evil.example`; yêu cầu `GET` không bị kiểm.

## `Conversation.running`

`running` cho biết hội thoại đang có một lượt chạy (khóa còn hạn). FE hiện **không** theo dõi lượt chạy ở nơi khác (tab khác, thiết bị khác): chỉ hiện trạng thái, không tự làm mới hay nối vào luồng. Gửi tiếp lúc đó nhận 409 `conversation_busy`. Hợp đồng không đổi.

## Khối `block_stop`

`block_stop` chỉ có `id`, không có `result`. Kết quả của một bước đi qua `block_delta` loại `status`; câu trả lời là các khối `text`.

## Mã lỗi HTTP

Thân lỗi HTTP chỉ có `code` và `request_id`; FE giữ bảng chuỗi hiển thị theo `code`, server không gửi câu chữ. Danh sách chính thức (`ApiErrorCode`):

| `code` | HTTP | Nghĩa |
|---|---|---|
| `invalid_request` | 422 | Thân hoặc tham số sai (kể cả `cursor` không hợp lệ) |
| `unauthorized` | 401 | Cần đăng nhập (ví dụ upload, đính kèm tài liệu) |
| `forbidden` | 403 | `Origin` không được phép |
| `not_found` | 404 | Không có hoặc không phải của người gọi (hội thoại, tài liệu, lượt cho feedback) |
| `conversation_busy` | 409 | Hội thoại đang có lượt chạy |
| `document_not_ready` | 409 | Tài liệu đính kèm chưa `ready` |
| `attachments_too_large` | 422 | Các tài liệu đính kèm của câu hỏi vượt trần token; bỏ bớt tài liệu rồi gửi lại. Server giả: đính kèm tài liệu đã `ready` có tên chứa `huge`. Server thật dùng mã này thay cho `invalid_request` ở trường hợp đó |
| `payload_too_large` | 413 | Tệp quá lớn |
| `unsupported_file` | 415 | Kiểu tệp không hỗ trợ |
| `input_blocked` | không dùng làm HTTP hiện nay | Bị guard chặn; xuất hiện trong luồng chat và ở `Document.error_code` |
| `rate_limited` | 429 | Quá tốc độ; có `Retry-After` |
| `quota_exceeded` | 429 ở upload | Hết lượt trong ngày; có `Retry-After` (trong luồng chat là sự kiện `error`, không phải HTTP) |
| `internal_error` | 500 | Lỗi của server |

Lỗi trong luồng chat dùng bộ mã riêng của sự kiện `error` (có `message` tiếng Việt do server gửi).
