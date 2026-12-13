import type { TurnAttachment } from "../chat/turns";
import { FileLabel, isImageFile } from "./AttachmentThumb";
import { ImageLightbox } from "./ImageLightbox";

const GONE_NOTE = "file không còn lưu";

function AttachmentView({ file }: { file: TurnAttachment }) {
  if (file.previewUrl === null) {
    return (
      <li className="min-w-0 max-w-full rounded-lg border bg-background px-3 py-2">
        <FileLabel file={file} note={GONE_NOTE} />
      </li>
    );
  }
  if (isImageFile(file)) {
    return (
      <li className="min-w-0 max-w-full">
        <ImageLightbox file={file} />
      </li>
    );
  }
  return (
    <li className="min-w-0 max-w-full">
      <a
        href={file.previewUrl}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={`Mở tệp ${file.filename} ở tab mới`}
        className="block rounded-lg border bg-background px-3 py-2 hover:bg-accent"
      >
        <FileLabel file={file} />
      </a>
    </li>
  );
}

/** The files of one message, in its bubble; wraps instead of overflowing a narrow screen. */
export function MessageAttachments({ attachments }: { attachments: readonly TurnAttachment[] }) {
  if (attachments.length === 0) return null;
  return (
    <ul aria-label="Tệp đính kèm" className="flex flex-wrap gap-2 whitespace-normal">
      {attachments.map((file) => (
        <AttachmentView key={file.key} file={file} />
      ))}
    </ul>
  );
}
