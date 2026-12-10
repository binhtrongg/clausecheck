import { ApiError, type ErrorCode } from "../api/errors";

const GENERIC = "Đã có lỗi xảy ra. Vui lòng thử lại.";

// HTTP errors carry only a code, so the Vietnamese wording lives here (server wording is
// used only for SSE error events).
const BY_CODE: Record<ErrorCode, string> = {
  invalid_request: "Yêu cầu không hợp lệ. Hãy kiểm tra nội dung rồi thử lại.",
  unauthorized: "Bạn cần đăng nhập để thực hiện thao tác này.",
  forbidden: "Yêu cầu bị từ chối. Hãy tải lại trang rồi thử lại.",
  not_found: "Không tìm thấy nội dung yêu cầu.",
  conversation_busy: "Hội thoại này đang xử lý một câu hỏi khác. Hãy chờ lượt đó xong.",
  document_not_ready: "Tài liệu đính kèm chưa xử lý xong. Hãy chờ rồi gửi lại.",
  attachments_too_large: "Các tài liệu đính kèm quá dài. Hãy bỏ bớt tài liệu rồi gửi lại.",
  payload_too_large: "Tệp quá lớn.",
  unsupported_file: "Định dạng tệp không được hỗ trợ (chỉ PDF hoặc ảnh).",
  input_blocked: "Nội dung bị từ chối vì không được phép.",
  rate_limited: "Bạn thao tác quá nhanh.",
  consent_required: "Bạn cần đồng ý với thông báo dữ liệu trước khi gửi.",
  quota_exceeded: "Bạn đã hết lượt hỏi hôm nay.",
  internal_error: "Hệ thống gặp lỗi. Vui lòng thử lại sau.",
};

function waitText(seconds: number): string {
  if (seconds < 60) return `${seconds} giây`;
  return `${Math.ceil(seconds / 60)} phút`;
}

/** Why a rename failed. A request that never got an answer (offline) is not an ApiError. */
export function describeRenameFailure(error: Error): string {
  if (!(error instanceof ApiError)) {
    return "Không đổi được tên: không kết nối được máy chủ. Tên cũ được giữ nguyên.";
  }
  if (error.code === "invalid_request") return "Tên không hợp lệ (1 đến 80 ký tự).";
  if (error.code === "not_found") return "Không đổi được tên: hội thoại không còn tồn tại.";
  return `Không đổi được tên. ${describeHttpFailure(error)}`;
}

/** The sentence shown to the user for a request that failed before any event. */
export function describeHttpFailure(error: Error): string {
  if (!(error instanceof ApiError)) return GENERIC;
  const base = error.code === null ? GENERIC : BY_CODE[error.code];
  if (error.status === 429 && error.retryAfterSeconds !== null) {
    return `${base} Hãy thử lại sau ${waitText(error.retryAfterSeconds)}.`;
  }
  return base;
}
