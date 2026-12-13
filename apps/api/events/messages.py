"""What the user reads for each error code. Never built from exception text."""

from events.schema import ErrorCode

# Sent with `upstream_error`: the clients need no new code to show it and offer a retry.
TRUNCATED_MESSAGE = (
    "Câu trả lời dài quá mức cho phép nên bị cắt, phần đã hiện (nếu có) chưa đầy đủ. "
    "Bạn bấm Thử lại hoặc hỏi hẹp hơn nhé."
)

ERROR_MESSAGES: dict[ErrorCode, str] = {
    "upstream_error": "Dịch vụ xử lý đang gặp sự cố. Vui lòng thử lại.",
    "internal_error": "Đã có lỗi hệ thống khi xử lý câu hỏi.",
    "budget_exceeded": "Hệ thống đã đạt hạn mức chi phí. Vui lòng quay lại sau.",
    "quota_exceeded": "Bạn đã hết lượt hỏi trong hôm nay.",
    "input_blocked": "Câu hỏi bị từ chối vì có nội dung không được phép.",
}

# A guest who is out of questions is told what signing in gives.
GUEST_QUOTA_MESSAGE = (
    "Bạn đã hết lượt hỏi trong hôm nay. Đăng nhập để có {limit} lượt hỏi mỗi ngày."
)
