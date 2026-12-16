# Chính sách dữ liệu

Bản đầy đủ của trang `/data-policy` trong ứng dụng, nơi hộp thoại đồng ý dẫn tới. Giữ hai nơi này khớp nhau: `apps/web/src/pages/DataPolicyPage.tsx`.

Bản này là demo kỹ thuật. Đừng tải hợp đồng hoặc giấy tờ thật. Trước khi gửi câu hỏi hay file, bạn phải đồng ý với thông báo trên giao diện; không đồng ý thì chỉ xem được. Hệ thống lưu lại ai đã đồng ý (mã khách hoặc tài khoản), phiên bản thông báo và thời điểm, và hỏi lại khi phiên bản thay đổi.

**Gửi ra ngoài.** Khi chạy với model thật, câu hỏi và nội dung file được gửi tới các nhà cung cấp dưới đây. Thông tin trong hai mục này theo chính sách của họ, đọc ngày 11/12/2026:

- **DeepSeek** (đọc ảnh, lập kế hoạch, viết câu trả lời, đặt tên hội thoại): lưu và xử lý tại Trung Quốc; dữ liệu nhập được giữ chừng nào còn tài khoản, không có thời hạn cố định. Chính sách có nêu mục đích huấn luyện model và không nói rõ dữ liệu gửi qua API có được dùng hay không, nên hãy coi như có thể. [Chính sách riêng tư](https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html), [điều khoản Open Platform](https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html).
- **Cloudflare Workers AI** (embedding câu tìm kiếm): không dùng nội dung để huấn luyện, không giữ đầu vào và đầu ra sau khi xử lý; có thể giữ siêu dữ liệu. [Data usage](https://developers.cloudflare.com/workers-ai/platform/data-usage/).

**Che thông tin cá nhân chỉ được một phần.** Email, số điện thoại và số giấy tờ có nhãn được che trước khi gửi. Tên người, địa chỉ và số không có nhãn vẫn lọt. Ảnh và PDF scan được gửi nguyên cho DeepSeek để đọc chữ, trước khi có chữ để che.

**Lưu trên máy chủ.** Hội thoại được giữ 7 ngày (khách) hoặc 30 ngày (đã đăng nhập) kể từ lần dùng cuối, và bạn xóa được. Nội dung file đính kèm bị xóa sau 24 giờ; nếu máy chủ lưu file ở Cloudflare R2, bucket còn một quy tắc xóa nốt sau tối đa 2 ngày. Tên, loại và dung lượng file được giữ cùng tin nhắn cho tới khi hội thoại bị xóa hoặc hết hạn (30 ngày kể từ lần dùng cuối với người đã đăng nhập); tên file chỉ chủ hội thoại thấy, không ghi vào log và không gửi cho model. Đừng đặt tên người hoặc thông tin cá nhân vào tên file. Máy chủ sao lưu cơ sở dữ liệu hằng ngày; bản sao lưu giữ hội thoại tối đa 3 ngày sau khi bạn xóa hoặc hội thoại hết hạn. Riêng bản chụp tạo trước mỗi lần nâng cấp hệ thống được giữ riêng và chưa có thời hạn xóa. Bản ghi đồng ý chưa có thời hạn xóa.
