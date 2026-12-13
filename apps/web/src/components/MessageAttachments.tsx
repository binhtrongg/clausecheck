import type { TurnAttachment } from "../chat/turns";
import { displayName, FileLabel, isImageFile } from "./AttachmentThumb";
import { ImageLightbox } from "./ImageLightbox";

const GONE_NOTE = "file không còn lưu";

function AttachmentView({ file }: { file: TurnAttachment }) {
  if (file.previewUrl === null) {
    // No blob: the page was reloaded or the file is another session's. Nothing is fetched.
    return (
      <li className="min-w-0 max-w-full rounded-lg border bg-background px-3 py-2">
        <FileLabel file={file} note={file.expired ? GONE_NOTE : undefined} />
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
        aria-label={`Mở tệp ${displayName(file)} ở tab mới`}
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
