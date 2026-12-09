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

## Fixture SSE

`fixtures/*.sse` đúng định dạng trên đường truyền (CRLF, `id` bằng `seq`, `ping` là comment), dùng để test reducer. Sinh lại: `uv run python -m contract.record`.

## Đăng nhập Google: callback lỗi

`GET /api/auth/google/callback` luôn trả 302 (đây là điều hướng của trình duyệt, không phải JSON). Khi thất bại nó chuyển về trang chủ với `?login_error=state` (state hoặc cookie đăng nhập sai, hết hạn) hoặc `?login_error=provider` (Google từ chối). FE xử lý hai giá trị này.

## Retry-After

Mọi phản hồi HTTP 429 (`rate_limited`, và `quota_exceeded` ở upload) mang header `Retry-After`: số giây nguyên, tối thiểu 1, sau đó mới nên gửi lại. OpenAPI khai header này cho từng 429. Với `rate_limited` đó là thời gian còn lại của cửa sổ một phút; `quota_exceeded` trong stream chat không phải HTTP 429 nên không có header (lượt reset lúc 00:00 UTC).

## Feedback

`POST /api/feedback` nhận `run_id`, `value` và `note` (tùy chọn, tối đa 500 ký tự), trả 204. Lượt không phải của người gọi hoặc không tồn tại là 404 `not_found`; thân yêu cầu sai là 422.
