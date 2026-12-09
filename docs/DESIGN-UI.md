# Giao diện Đam

Giao diện tối giản: nền trắng, thanh bên xám nhạt, một màu nhấn xanh (`primary`), chữ Be Vietnam Pro. Mascot Đam là nét nhận diện duy nhất có màu riêng.

## Nền tảng

- Thành phần: shadcn/ui (`apps/web/src/components/ui`) và AI Elements (`src/components/ai-elements`: `conversation`, `message`, `suggestion`, `chain-of-thought`). Các file này là bản sao đã tỉa; thêm thành phần mới bằng `pnpm dlx shadcn@latest add <tên>` hoặc `@ai-elements/<tên>` rồi bỏ phần không dùng. Cấu hình ở `apps/web/components.json`.
- Theme: một nguồn duy nhất là khối `:root` trong `apps/web/src/styles.css`, dùng đúng tên token ngữ nghĩa của shadcn (`background`, `primary`, `muted`, ...). Chỉ có chế độ sáng.
- Màu cứng chỉ được nằm trong `styles.css` và `components/Mascot.tsx`; `pnpm check:colors` kiểm tra điều này.
- Font: `@fontsource/be-vietnam-pro` (400, 500, 600), tải tại chỗ, không gọi mạng ngoài.

## Định tuyến và dữ liệu

- TanStack Router (`apps/web/src/router.tsx`): `/` là hội thoại mới, `/c/:conversationId` là hội thoại đã lưu, đường dẫn lạ chuyển về `/`. URL là nguồn sự thật cho hội thoại đang mở; hội thoại mới được thay `/` bằng `/c/<id>` ngay khi server đặt id.
- TanStack Query (`src/api/queries.ts`): `me`, điều luật và danh sách hội thoại. Không tự thử lại và không refetch khi đổi tab. Danh sách được làm mới khi một lượt hỏi kết thúc hoặc sau khi xóa.
- Máy chủ phải trả `index.html` cho mọi đường dẫn không phải `/api` (Caddy đã có `try_files`).

## Bố cục

- Máy tính: thanh bên 260 px (logo, hội thoại mới, lịch sử, số lượt hỏi và đăng nhập), vùng chat tối đa 720 px, panel nguyên văn điều luật 400 px bên phải.
- Điện thoại: thanh bên thành ngăn kéo, panel điều luật thành tấm trượt từ dưới lên, số lượt hỏi nằm ngay trên ô nhập.
- Trích dẫn là chip nhỏ ngay trong câu trả lời; điều luật được trích mà câu không nhắc inline được liệt kê dưới câu trả lời.

## Mascot

`components/Mascot.tsx` có sáu trạng thái: `idle` (màn hình trống, logo), `thinking` (chờ phản hồi đầu), `searching` (đang chạy các bước), `done` (đã có các bước đã thực hiện), `refuse` (nội dung bị từ chối), `error` (lỗi, hết lượt). Chuyển động tắt khi người dùng chọn giảm chuyển động.
