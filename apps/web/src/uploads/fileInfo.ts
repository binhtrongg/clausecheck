const BYTES_PER_KB = 1024;
const BYTES_PER_MB = BYTES_PER_KB * 1024;
const NAME_HEAD_CHARS = 14;
const NAME_TAIL_CHARS = 8;

/** Size as people read it ("1,2 MB"), with the Vietnamese decimal comma. */
export function formatFileSize(bytes: number): string {
  const [value, unit] =
    bytes >= BYTES_PER_MB
      ? [bytes / BYTES_PER_MB, "MB"]
      : [Math.max(bytes, 1) / BYTES_PER_KB, "KB"];
  return `${value.toFixed(1).replace(".", ",")} ${unit}`;
}

/** Keeps the start and the end (with the extension) of a long name and drops the middle. */
export function truncateMiddle(name: string): string {
  if (name.length <= NAME_HEAD_CHARS + NAME_TAIL_CHARS + 1) return name;
  return `${name.slice(0, NAME_HEAD_CHARS)}…${name.slice(-NAME_TAIL_CHARS)}`;
}

export function isImageType(mimeType: string): boolean {
  return mimeType.startsWith("image/");
}
