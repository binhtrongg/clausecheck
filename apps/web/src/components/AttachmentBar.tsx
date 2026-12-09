import { useRef } from "react";
import { useSession } from "../session/sessionContext";
import {
  describeDocumentFailure,
  describeUploadFailure,
} from "../uploads/attachmentMessages";
import {
  isUnauthorized,
  MAX_ATTACHMENTS,
  type Attachment,
  type Attachments,
} from "../uploads/useAttachments";
import { LoginLink } from "./LoginLink";

const ACCEPT = "application/pdf,image/*";
export const SENSITIVE_NOTE =
  "Hãy che thông tin nhạy cảm (số CCCD, số tài khoản, mã số thuế…) trước khi đính kèm.";

function statusText(item: Attachment): { text: string; alert: boolean } {
  if (item.uploadError !== null) {
    return { text: describeUploadFailure(item.uploadError), alert: true };
  }
  const document = item.document;
  if (document === null) return { text: "Đang tải lên…", alert: false };
  if (document.status === "failed") {
    return { text: describeDocumentFailure(document), alert: true };
  }
  if (document.status === "pending") {
    const progress = document.pages ? ` (${document.pages_done}/${document.pages} trang)` : "";
    return { text: `Đang xử lý${progress}…`, alert: false };
  }
  return { text: "Sẵn sàng", alert: false };
}

export function AttachmentBar({ attachments }: { attachments: Attachments }) {
  const { me } = useSession();
  const inputRef = useRef<HTMLInputElement>(null);
  const isGuest = me?.kind !== "user";
  const full = attachments.items.length >= MAX_ATTACHMENTS;

  return (
    <div className="attachments">
      {isGuest ? (
        <p className="turn-note">
          Cần đăng nhập để đính kèm tệp. <LoginLink />
        </p>
      ) : (
        <>
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPT}
            className="visually-hidden"
            aria-label="Chọn tệp PDF hoặc ảnh"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) attachments.add(file);
              event.target.value = "";
            }}
          />
          <button type="button" disabled={full} onClick={() => inputRef.current?.click()}>
            📎 Đính kèm PDF hoặc ảnh
          </button>
          <p className="turn-note">{SENSITIVE_NOTE}</p>
        </>
      )}
      <ul className="attachment-list">
        {attachments.items.map((item) => {
          const { text, alert } = statusText(item);
          return (
            <li key={item.key}>
              <span>{item.filename}</span>{" "}
              <span role={alert ? "alert" : "status"}>{text}</span>
              {isUnauthorized(item.uploadError) && <LoginLink />}
              <button
                type="button"
                aria-label={`Bỏ tệp ${item.filename}`}
                onClick={() => attachments.remove(item.key)}
              >
                ✕
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
