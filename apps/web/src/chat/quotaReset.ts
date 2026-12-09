/** Daily quota resets at 00:00 UTC (BACKEND.md). */
export function nextQuotaReset(now: Date): Date {
  return new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1));
}

/** Local wall-clock time of the next reset, e.g. "07:00". */
export function describeQuotaReset(now: Date = new Date()): string {
  const time = new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit" }).format(
    nextQuotaReset(now),
  );
  return `Lượt hỏi sẽ được đặt lại lúc ${time}.`;
}
