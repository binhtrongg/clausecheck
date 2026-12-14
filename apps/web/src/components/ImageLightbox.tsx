import { useEffect, useRef, useState } from "react";
import { XIcon } from "lucide-react";
import { displayName, ImageThumb, type FileView } from "./AttachmentThumb";

/** An image thumbnail that opens full size over the page; Esc closes and focus returns. */
export function ImageLightbox({ file }: { file: FileView }) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const trigger = triggerRef.current;
    closeRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
      // The close button is the only control, so Tab stays on it.
      if (event.key === "Tab") {
        event.preventDefault();
        closeRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      trigger?.focus();
    };
  }, [open]);

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        aria-label={`Xem ảnh ${displayName(file)}`}
        className="max-w-full rounded-lg focus-visible:ring-2 focus-visible:ring-ring"
        onClick={() => setOpen(true)}
      >
        <ImageThumb file={file} className="size-28" />
      </button>
      {open && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={displayName(file)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
          onClick={() => setOpen(false)}
        >
          <img
            src={file.previewUrl ?? undefined}
            alt={displayName(file)}
            className="max-h-full max-w-full rounded-lg object-contain"
            onClick={(event) => event.stopPropagation()}
          />
          <button
            ref={closeRef}
            type="button"
            aria-label="Đóng ảnh"
            className="absolute top-4 right-4 rounded-full bg-background p-2"
            onClick={() => setOpen(false)}
          >
            <XIcon className="size-5" />
          </button>
        </div>
      )}
    </>
  );
}
