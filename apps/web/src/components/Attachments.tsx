import { useRef } from "react";
import { PaperclipIcon, XIcon } from "lucide-react";
import { useSession } from "../session/sessionContext";
import { describeDocumentFailure, describeUploadFailure } from "../uploads/attachmentMessages";
import {
  isUnauthorized,
  MAX_ATTACHMENTS,
  type Attachment,
  type Attachments,
} from "../uploads/useAttachments";
import { kindOfMime, truncateMiddle } from "../uploads/fileInfo";
import { FileLabel, ImageThumb, isImageFile } from "./AttachmentThumb";
import { LoginLink } from "./LoginLink";
import { InputGroupButton } from "@/components/ui/input-group";

const ACCEPT = "application/pdf,image/*";
const SENSITIVE_NOTE =
  "Hãy che thông tin nhạy cảm (số CCCD, số tài khoản, mã số thuế…) trước khi đính kèm.";

function statusText(item: Attachment): { text: string; alert: boolean } {
  if (item.uploadError !== null) {
    return { text: describeUploadFailure(item.uploadError), alert: true };
  }
  const { document } = item;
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

/** Paperclip button with its hidden file picker; enabled for signed-in users only. */
export function AttachButton({ attachments }: { attachments: Attachments }) {
  const { me } = useSession();
  const inputRef = useRef<HTMLInputElement>(null);
  const isGuest = me?.kind !== "user";
  const consented = me?.consent.accepted === true;
  return (
    <>
      {!isGuest && (
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          className="sr-only"
          aria-label="Chọn tệp PDF hoặc ảnh"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) attachments.add(file);
            event.target.value = "";
          }}
        />
      )}
      <InputGroupButton
        aria-label="Đính kèm tệp"
        size="icon-sm"
        disabled={isGuest || !consented || attachments.items.length >= MAX_ATTACHMENTS}
        onClick={() => inputRef.current?.click()}
      >
        <PaperclipIcon />
      </InputGroupButton>
    </>
  );
}

/** One row per attached file: its picture or icon, and its upload or processing status. */
export function AttachmentList({ attachments }: { attachments: Attachments }) {
  if (attachments.items.length === 0) return null;
  return (
    <ul className="flex w-full flex-col gap-2 px-3 pt-3 text-sm">
      {attachments.items.map((item) => {
        const { text, alert } = statusText(item);
        const file = {
          filename: item.filename,
          kind: kindOfMime(item.mimeType),
          size: item.size,
          previewUrl: item.previewUrl,
        };
        return (
          <li key={item.key} className="flex items-center gap-3">
            {isImageFile(file) ? (
              <ImageThumb file={file} className="size-16" />
            ) : (
              <FileLabel file={file} />
            )}
            <div className="flex min-w-0 flex-col">
              {isImageFile(file) && (
                <span className="truncate font-medium" title={item.filename}>
                  {truncateMiddle(item.filename)}
                </span>
              )}
              <span
                role={alert ? "alert" : "status"}
                className={alert ? "text-destructive" : "text-muted-foreground"}
              >
                {text}
              </span>
              {isUnauthorized(item.uploadError) && <LoginLink />}
            </div>
            <InputGroupButton
              className="ml-auto shrink-0"
              size="icon-xs"
              aria-label={`Bỏ tệp ${item.filename}`}
              onClick={() => attachments.remove(item.key)}
            >
              <XIcon />
            </InputGroupButton>
          </li>
        );
      })}
    </ul>
  );
}

/** Why attaching is unavailable, or what to hide before attaching. */
export function AttachmentNote() {
  const { me } = useSession();
  if (me?.kind === "user") return <p>{SENSITIVE_NOTE}</p>;
  return (
    <p>
      Cần đăng nhập để đính kèm tệp. <LoginLink />
    </p>
  );
}
