"""What the user reads for each error code. Never built from exception text."""

from events.schema import ErrorCode

ERROR_MESSAGES: dict[ErrorCode, str] = {
    "upstream_error": "Dịch vụ xử lý đang gặp sự cố. Vui lòng thử lại.",
    "internal_error": "Đã có lỗi hệ thống khi xử lý câu hỏi.",
    "budget_exceeded": "Hệ thống đã đạt hạn mức chi phí. Vui lòng quay lại sau.",
    "quota_exceeded": "Bạn đã hết lượt hỏi trong hôm nay.",
    "input_blocked": "Câu hỏi bị từ chối vì có nội dung không được phép.",
}
