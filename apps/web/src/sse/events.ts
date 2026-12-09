import type { Event } from "../api/types";

const EVENT_TYPES: ReadonlySet<string> = new Set<Event["type"]>([
  "run_start",
  "block_start",
  "block_delta",
  "block_stop",
  "quota_update",
  "title",
  "run_delta",
  "run_stop",
  "error",
]);

const SCHEMA_VERSION = 1;

export type DecodeResult =
  | { kind: "event"; event: Event }
  | { kind: "ignored"; reason: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Checks the envelope shared by every event (v, run_id, seq, type). Field-level shapes
 * are guaranteed by the generated schema on the server; checking the envelope is enough
 * to keep the reducer from crashing on a stray or newer-version payload.
 */
export function isEvent(value: unknown): value is Event {
  return (
    isRecord(value) &&
    value.v === SCHEMA_VERSION &&
    typeof value.run_id === "string" &&
    typeof value.seq === "number" &&
    typeof value.type === "string" &&
    EVENT_TYPES.has(value.type)
  );
}

/** Never throws: unknown or malformed payloads are reported so the caller can log them. */
export function decodeEvent(data: string): DecodeResult {
  let parsed: unknown;
  try {
    parsed = JSON.parse(data);
  } catch {
    return { kind: "ignored", reason: "invalid_json" };
  }
  if (isEvent(parsed)) return { kind: "event", event: parsed };
  const type = isRecord(parsed) && typeof parsed.type === "string" ? parsed.type : "?";
  return { kind: "ignored", reason: `unsupported_event:${type}` };
}
