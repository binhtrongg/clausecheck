import { FileTextIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { formatFileSize, isImageType, truncateMiddle } from "../uploads/fileInfo";

export interface FileView {
  filename: string;
  mimeType: string;
  size: number;
  previewUrl: string | null;
}

/** A square picture of the file; `className` sets the size. */
export function ImageThumb({ file, className }: { file: FileView; className: string }) {
  return (
    <img
      src={file.previewUrl ?? undefined}
      alt={file.filename}
      className={cn("shrink-0 rounded-lg border object-cover", className)}
    />
  );
}

/** Icon, name cut in the middle, and size: how a PDF (or any non-image) is shown. */
export function FileLabel({ file, note }: { file: FileView; note?: string }) {
  return (
    <span className="flex min-w-0 max-w-full items-center gap-2 text-left">
      <FileTextIcon className="size-8 shrink-0 text-muted-foreground" aria-hidden />
      <span className="flex min-w-0 flex-col">
        <span className="truncate text-sm font-medium" title={file.filename}>
          {truncateMiddle(file.filename)}
        </span>
        <span className="text-xs text-muted-foreground">
          {note ?? formatFileSize(file.size)}
        </span>
      </span>
    </span>
  );
}

export const isImageFile = (file: FileView): boolean =>
  file.previewUrl !== null && isImageType(file.mimeType);
