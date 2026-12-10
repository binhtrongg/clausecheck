import type { ErrorBody } from "./types";

export type ErrorCode = ErrorBody["code"];

/** HTTP-level failure. Only `code` and `request_id` come from the server; there is no message. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: ErrorCode | null;
  readonly requestId: string | null;
  /** Seconds from the Retry-After header, when the server sent one. */
  readonly retryAfterSeconds: number | null;

  constructor(
    status: number,
    code: ErrorCode | null,
    requestId: string | null,
    retryAfterSeconds: number | null,
  ) {
    super(`API error ${status} ${code ?? "unknown"}`);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

const ERROR_CODES: ReadonlySet<string> = new Set<ErrorCode>([
  "invalid_request",
  "unauthorized",
  "forbidden",
  "not_found",
  "conversation_busy",
  "document_not_ready",
  "payload_too_large",
  "unsupported_file",
  "input_blocked",
  "rate_limited",
  "quota_exceeded",
  "consent_required",
  "internal_error",
]);

function isErrorCode(value: unknown): value is ErrorCode {
  return typeof value === "string" && ERROR_CODES.has(value);
}

/** The server has no acceptance of the current notice for this caller. */
export function isConsentRequired(error: unknown): boolean {
  return error instanceof ApiError && error.code === "consent_required";
}

/** Retry-After may be delta-seconds or an HTTP date; both become seconds from now. */
export function parseRetryAfter(header: string | null, nowMs: number = Date.now()): number | null {
  if (header === null) return null;
  const seconds = Number(header);
  if (header.trim() !== "" && Number.isFinite(seconds) && seconds >= 0) return Math.ceil(seconds);
  const dateMs = Date.parse(header);
  if (Number.isNaN(dateMs)) return null;
  return Math.max(0, Math.ceil((dateMs - nowMs) / 1000));
}

async function readErrorFields(
  response: Response,
): Promise<{ code: ErrorCode | null; requestId: string | null }> {
  try {
    const body: unknown = await response.json();
    if (typeof body !== "object" || body === null) return { code: null, requestId: null };
    const code = "code" in body && isErrorCode(body.code) ? body.code : null;
    const requestId =
      "request_id" in body && typeof body.request_id === "string" ? body.request_id : null;
    return { code, requestId };
  } catch {
    // Proxy error pages (e.g. 502 from Caddy) are not JSON; the status alone is reported.
    return { code: null, requestId: null };
  }
}

export async function toApiError(response: Response): Promise<ApiError> {
  const { code, requestId } = await readErrorFields(response);
  const retryAfter = parseRetryAfter(response.headers.get("Retry-After"));
  return new ApiError(response.status, code, requestId, retryAfter);
}
