import { afterEach, describe, expect, it, vi } from "vitest";
import { submitFeedback } from "./submitFeedback";

const REQUEST = { run_id: "r1", value: "up", note: null } as const;
const notFound = () => Response.json({ code: "not_found", request_id: "q" }, { status: 404 });

afterEach(() => vi.unstubAllGlobals());

describe("submitFeedback", () => {
  it("retries once after a pause when the first answer is 404", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(notFound())
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const wait = vi.fn(() => Promise.resolve());
    await submitFeedback(REQUEST, wait);
    expect(wait).toHaveBeenCalledWith(1000);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("gives up after a second 404", async () => {
    const fetchMock = vi.fn(() => Promise.resolve(notFound()));
    vi.stubGlobal("fetch", fetchMock);
    await expect(submitFeedback(REQUEST, () => Promise.resolve())).rejects.toMatchObject({
      status: 404,
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not retry other errors", async () => {
    const forbidden = () => Response.json({ code: "forbidden" }, { status: 403 });
    const fetchMock = vi.fn(() => Promise.resolve(forbidden()));
    vi.stubGlobal("fetch", fetchMock);
    await expect(submitFeedback(REQUEST, () => Promise.resolve())).rejects.toMatchObject({
      status: 403,
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
