import { describe, expect, it } from "vitest";
import { parseRetryAfter, toApiError } from "./errors";

describe("parseRetryAfter", () => {
  it("reads delta-seconds", () => {
    expect(parseRetryAfter("30")).toBe(30);
  });

  it("reads an HTTP date relative to now", () => {
    const now = Date.parse("2026-01-01T00:00:00Z");
    expect(parseRetryAfter("Thu, 01 Jan 2026 00:01:00 GMT", now)).toBe(60);
  });

  it("returns null for a missing or garbage header", () => {
    expect(parseRetryAfter(null)).toBeNull();
    expect(parseRetryAfter("soon")).toBeNull();
    expect(parseRetryAfter("")).toBeNull();
  });
});

describe("toApiError", () => {
  it("keeps status, code, request id and Retry-After", async () => {
    const response = new Response(JSON.stringify({ code: "rate_limited", request_id: "req1" }), {
      status: 429,
      headers: { "Retry-After": "12" },
    });
    expect(await toApiError(response)).toMatchObject({
      status: 429,
      code: "rate_limited",
      requestId: "req1",
      retryAfterSeconds: 12,
    });
  });

  it("falls back to the status when the body is not JSON", async () => {
    const error = await toApiError(new Response("<html>bad gateway</html>", { status: 502 }));
    expect(error).toMatchObject({ status: 502, code: null, requestId: null });
  });

  it("ignores a code the contract does not define", async () => {
    const response = new Response(JSON.stringify({ code: "teapot" }), { status: 400 });
    expect((await toApiError(response)).code).toBeNull();
  });
});
