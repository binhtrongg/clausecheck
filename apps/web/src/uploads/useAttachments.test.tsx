// @vitest-environment jsdom
import { act, renderHook, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Document } from "../api/types";
import { jsonResponse, requestsTo, stubApi } from "../testSupport/mockApi";
import { useAttachments } from "./useAttachments";

const READY: Document = {
  doc_id: "d1", filename: "hd.pdf", status: "ready", pages: 1, pages_done: 1,
  error_code: null, expires_at: "t",
};

afterEach(() => vi.unstubAllGlobals());

describe("useAttachments", () => {
  it("uploads under StrictMode, whose remount must not leave an aborted controller", async () => {
    const fetchMock = stubApi({ "POST /api/upload": jsonResponse(READY, 202) });
    const { result } = renderHook(() => useAttachments(), { wrapper: StrictMode });

    act(() => result.current.add(new File(["x"], "hd.pdf", { type: "application/pdf" })));

    await waitFor(() => expect(result.current.readyIds).toEqual(["d1"]));
    expect(requestsTo(fetchMock, "POST /api/upload")[0][1]?.signal?.aborted).toBe(false);
  });
});
