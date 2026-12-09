import type { Document } from "../api/types";
import { describeHttpFailure } from "../chat/failureMessages";

const DOCUMENT_ERRORS: Record<NonNullable<Document["error_code"]>, string> = {
  unsupported_file: "Định dạng tệp không được hỗ trợ (chỉ PDF hoặc ảnh).",
  input_blocked: "Tệp bị từ chối vì chứa nội dung không được phép.",
  ocr_failed: "Không đọc được chữ trong tệp. Hãy thử tệp rõ hơn.",
  internal_error: "Hệ thống không xử lý được tệp. Vui lòng thử lại.",
};

const GENERIC = "Không xử lý được tệp. Vui lòng thử lại.";

export function describeDocumentFailure(document: Document): string {
  return document.error_code === null ? GENERIC : DOCUMENT_ERRORS[document.error_code];
}

export function describeUploadFailure(error: Error): string {
  return describeHttpFailure(error);
}
