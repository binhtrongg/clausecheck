# Web (React + Vite)

Giao diện chat của trợ lý hỏi đáp luật lao động. Kiểu API sinh từ schema của backend
(`src/api/types.ts`, chạy `pnpm gen:types`). Đây không phải tư vấn pháp lý.

## Chạy với server giả của hợp đồng

Không cần khóa hay biến môi trường. Hai cửa sổ terminal:

```
cd apps/api && uv run uvicorn contract.mock.app:app --port 8000
cd apps/web && pnpm install && pnpm dev
```

Mở http://localhost:5173. Vite chuyển `/api` tới cổng 8000 (cùng origin, nên cookie hoạt động).

- Mặc định là khách. "Đăng nhập với Google" trỏ vào bản giả, đăng nhập luôn thành công.
- Gõ `mock:answer`, `mock:tools`, `mock:long`, `mock:upstream`, `mock:budget`, `mock:quota`,
  `mock:blocked`, `mock:busy`, `mock:ratelimit` làm câu hỏi để thấy từng kịch bản.
  Bảng đầy đủ ở `apps/api/contract/README.md`.

## Kiểm tra

```
pnpm typecheck && pnpm lint && pnpm test      # đơn vị và thành phần, không cần mạng
pnpm build
pnpm exec playwright install chromium         # một lần
pnpm test:e2e                                 # Playwright; tự chạy server giả và Vite
```

`pnpm test:e2e` không nằm trong `pnpm test` và chưa chạy trong CI.

## Cấu trúc

- `src/sse`: bộ phân tích SSE và giải mã sự kiện.
- `src/chat`: reducer dựng cây khối (`reducer.ts`), trạng thái hội thoại (`turns.ts`), thông báo lỗi.
- `src/components`: giao diện (`ui/` của shadcn, `ai-elements/` của AI Elements; xem `docs/DESIGN-UI.md`). `src/session`, `src/conversations`, `src/uploads`, `src/feedback`: từng tính năng.
- Không lưu nội dung hội thoại vào localStorage; mọi thứ nằm trong bộ nhớ trang.
