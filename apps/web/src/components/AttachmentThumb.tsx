import { FileTextIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  formatFileSize,
  truncateMiddle,
  UNNAMED_FILE,
  type FileKind,
} from "../uploads/fileInfo";

export interface FileView {
  /** Null when no name is known. */
  filename: string | null;
  kind: FileKind | null;
  /** Null when no size is known; it is then not shown, never guessed. */
  size: number | null;
  previewUrl: string | null;
}

export const displayName = (file: FileView): string => file.filename ?? UNNAMED_FILE;

/** A square picture of the file; `className` sets the size. */
export function ImageThumb({ file, className }: { file: FileView; className: string }) {
  return (
    <img
      src={file.previewUrl ?? undefined}
      alt={displayName(file)}
      className={cn("shrink-0 rounded-lg border object-cover", className)}
    />
  );
}

/** Icon, name cut in the middle, and size (or `note`): how a file without a picture is shown. */
export function FileLabel({ file, note }: { file: FileView; note?: string }) {
  const detail = note ?? (file.size === null ? null : formatFileSize(file.size));
  return (
    <span className="flex min-w-0 max-w-full items-center gap-2 text-left">
      <FileTextIcon className="size-8 shrink-0 text-muted-foreground" aria-hidden />
      <span className="flex min-w-0 flex-col">
        <span className="truncate text-sm font-medium" title={displayName(file)}>
          {truncateMiddle(displayName(file))}
        </span>
        {detail !== null && <span className="text-xs text-muted-foreground">{detail}</span>}
      </span>
    </span>
  );
}

export const isImageFile = (file: FileView): boolean =>
  file.previewUrl !== null && file.kind === "image";
