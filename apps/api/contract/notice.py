"""The data notice a caller accepts before anything of theirs is sent to a provider.

Change the text and the version together: a new version asks everyone again.
"""

NOTICE_VERSION = "2026-12-11"
NOTICE_TEXT = (
    "Câu hỏi và file bạn gửi được xử lý bởi DeepSeek (Trung Quốc) và Cloudflare Workers AI "
    "để tạo câu trả lời. Thông tin cá nhân được che trước khi gửi nhưng bạn không nên tải "
    "hợp đồng hoặc giấy tờ thật. Đây là bản demo kỹ thuật, không phải tư vấn pháp lý."
)
DEFAULT_POLICY_URL = "https://github.com/binhtrongg/clausecheck#chính-sách-dữ-liệu"
