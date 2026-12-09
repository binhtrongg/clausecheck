# Hướng giao diện Đam — bản nền đang chuẩn bị

Giao diện tra cứu lấy cảm hứng từ giấy và mực: nền ấm, xanh mòng két trầm và vàng đánh dấu điều luật. Ưu tiên vùng đọc, chữ rõ ràng, điều khiển dễ chạm và thông tin trạng thái có chữ đi kèm. Bảng màu và thang đo nằm trong `apps/web/src/design-tokens.css`; giao diện chính chưa được chuyển sang hệ token.

- Font: Noto Sans Variable (gói tại chỗ `@fontsource-variable/noto-sans` 5.3.1), hiện dùng trong trang xem trước.
- Cỡ chữ: 14, 16, 20, 32 px; nội dung dài 16 px, dòng cao 1,65, rộng tối đa 70 ký tự.
- Khoảng cách: 4, 8, 12, 16, 24, 32 px. Bo góc: 6, 12, 16 px.
- Chuyển động: 120 ms và 220 ms; đường cong `cubic-bezier(0.2, 0, 0, 1)`.
- `border` là đường trang trí nhạt; `border-strong` và `input` dùng cho viền điều khiển. Trang `/dev/tokens` chỉ tồn tại trong dev.
- Citation giữ vàng kiểu bút đánh dấu; warning dùng hổ phách riêng, thêm biểu tượng và viền trái. Bước đang chạy có chấm và viền `primary` để phân biệt với các bề mặt secondary/accent gần màu. Bước đã xong và success cố ý dùng cùng cặp màu, nhưng giữ tên ngữ nghĩa riêng để có thể thay đổi độc lập khi dùng trong các ngữ cảnh khác nhau; cả hai đều cần nhãn hoặc biểu tượng.
- Nút xóa dùng cặp `destructive` / `destructive-foreground` ở cả hai chế độ; foreground là màu chữ trên nền destructive, kể cả ở chế độ tối.

Đối chiếu các cặp token bằng `node apps/web/scripts/check-contrast.mjs`. Ngưỡng là 4,5:1 cho chữ và 3:1 cho thành phần giao diện. Bảng này chỉ kiểm tra các cặp được khai báo, không thay thế kiểm tra toàn bộ giao diện sau khi triển khai.

| Token | Sáng | Tối |
| --- | ---: | ---: |
| background | 14.76:1 | 15.34:1 |
| card | 15.65:1 | 13.08:1 |
| popover | 15.65:1 | 13.08:1 |
| primary | 7.67:1 | 7.80:1 |
| secondary | 10.07:1 | 9.47:1 |
| muted | 7.45:1 | 8.35:1 |
| accent | 9.99:1 | 9.47:1 |
| destructive | 7.46:1 | 9.08:1 |
| citation | 8.99:1 | 7.80:1 |
| step-running | 9.99:1 | 9.47:1 |
| step-done | 9.27:1 | 9.19:1 |
| success | 9.27:1 | 9.19:1 |
| warning | 9.27:1 | 8.57:1 |
| user-bubble | 7.67:1 | 7.80:1 |
| assistant-surface | 15.65:1 | 13.08:1 |
| border-strong / background (UI) | 3.88:1 | 5.54:1 |
| input / background (UI) | 3.88:1 | 5.54:1 |
| ring / background (UI) | 7.23:1 | 9.31:1 |
| mascot-accent / background (UI) | 7.23:1 | 9.31:1 |
| border-strong / card (UI) | 4.11:1 | 4.73:1 |
| input / card (UI) | 4.11:1 | 4.73:1 |
| primary / step-running (UI) | 6.45:1 | 5.58:1 |
