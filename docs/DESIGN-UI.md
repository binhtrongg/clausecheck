# Hướng giao diện Đam — bản nền đang chuẩn bị

Giao diện tra cứu lấy cảm hứng từ giấy và mực: nền ấm, xanh mòng két trầm và vàng đánh dấu điều luật. Ưu tiên vùng đọc, chữ rõ ràng, điều khiển dễ chạm và thông tin trạng thái có chữ đi kèm. Bảng màu và thang đo nằm trong `apps/web/src/design-tokens.css`; việc chuyển toàn bộ giao diện sang token còn được hoàn tất ở PR 2.

- Font: Noto Sans Variable (gói tại chỗ `@fontsource-variable/noto-sans` 5.3.1), cùng một họ chữ cho hai tập con Latin (35.820 byte, preload) và tiếng Việt (14.456 byte), phân biệt bằng `unicode-range`. Không tải font từ mạng ngoài.
- Cỡ chữ: 14, 16, 20, 32 px; nội dung dài 16 px, dòng cao 1,65, rộng tối đa 70 ký tự.
- Khoảng cách: 4, 8, 12, 16, 24, 32 px. Bo góc: 6, 12, 16 px.
- Chuyển động: 120 ms và 220 ms; đường cong `cubic-bezier(0.2, 0, 0, 1)`.
- `border` là đường trang trí nhạt; `border-strong` và `input` dùng cho viền điều khiển. Trang `/dev/tokens` chỉ tồn tại trong dev.
- Citation giữ vàng kiểu bút đánh dấu; warning dùng hổ phách riêng, thêm biểu tượng và viền trái. Bước đang chạy có chấm và viền `primary` để phân biệt với các bề mặt secondary/accent gần màu. Bước đã xong và success cố ý dùng cùng cặp màu, nhưng giữ tên ngữ nghĩa riêng để có thể thay đổi độc lập khi dùng trong các ngữ cảnh khác nhau; cả hai đều cần nhãn hoặc biểu tượng.
- Nút xóa dùng cặp `destructive` / `destructive-foreground` ở cả hai chế độ; foreground là màu chữ trên nền destructive, kể cả ở chế độ tối.

Kích thước build tham khảo (gzip): `main` trước PR nền JS 78,31 kB, CSS 1,57 kB; Streamdown ban đầu có chunk Markdown 168,55 kB. Sau khi loại `rehype-raw` khỏi bundle, chunk Markdown còn 119,42 kB; JS khởi đầu 79,89 kB, CSS 4,85 kB, các chunk nhỏ khoảng 0,45 kB. Font không tính trong các số này. Chunk được tải lười và tải trước khi ô nhập được focus.

Phân tích module sau khi loại HTML thô (kích thước module trước minify/gzip, không cộng trực tiếp thành kích thước tải): Streamdown 135 kB, marked 73 kB, tailwind-merge 62 kB, micromark-core-commonmark 61 kB, mdast-util-to-markdown 38 kB, remend 37 kB. Không có module Shiki, KaTeX, Mermaid hay Cytoscape, cũng không có gói ngôn ngữ/theme tô mã. Streamdown còn mã tích hợp tô mã và sơ đồ; không cài plugin code/math/mermaid và điểm vào sơ đồ được thay bằng stub rỗng. `rehype-raw` được thay bằng module báo lỗi nếu vô tình gọi; chỉ dùng sanitize và harden. HTML thô và ảnh không được render.

Phương án thử `react-markdown` + `remark-gfm` + `remend` cho chunk 59,13 kB gzip và qua cùng các kiểm thử Markdown/chat đã chạy, nhưng quyết định của dự án là giữ Streamdown. Phương án thử không được cài trong bản giao hàng.

Kiểm tra PR 2: `e2e/capture-theme.mjs` đổi riêng `design-tokens.css` sang bảng màu thử, chụp chat thật với dữ liệu giả ở hai kích thước, hai chế độ và năm trạng thái, đối chiếu các thuộc tính màu tính toán với bảng cũ, rồi khôi phục file. Ảnh bằng chứng nằm trong `apps/web/e2e/screenshots/pr2/`; chạy thêm `pnpm check:colors` để phát hiện màu cứng trong mã giao diện. Việc so khớp thuộc tính CSS không thay thế đánh giá bằng mắt hoặc kiểm tra tương phản cho nội dung mới.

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
