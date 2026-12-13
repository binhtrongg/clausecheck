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

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const pdf = () => new File(["x"], "hd.pdf", { type: "application/pdf" });

describe("useAttachments", () => {
  it("uploads under StrictMode, whose remount must not leave an aborted controller", async () => {
    const fetchMock = stubApi({ "POST /api/upload": jsonResponse(READY, 202) });
    const { result } = renderHook(() => useAttachments(), { wrapper: StrictMode });

    act(() => result.current.add(new File(["x"], "hd.pdf", { type: "application/pdf" })));

    await waitFor(() => expect(result.current.readyIds).toEqual(["d1"]));
    expect(requestsTo(fetchMock, "POST /api/upload")[0][1]?.signal?.aborted).toBe(false);
  });

  it("makes a preview URL per file and revokes it when the file is removed", async () => {
    stubApi({ "POST /api/upload": jsonResponse(READY, 202) });
    const create = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:one");
    const revoke = vi.spyOn(URL, "revokeObjectURL");
    const { result } = renderHook(() => useAttachments());
    act(() => result.current.add(pdf()));
    expect(create).toHaveBeenCalledTimes(1);
    expect(result.current.items[0].previewUrl).toBe("blob:one");
    act(() => result.current.remove(result.current.items[0].key));
    expect(revoke).toHaveBeenCalledWith("blob:one");
    expect(result.current.items).toHaveLength(0);
  });

  it("revokes what is still in the list when the composer goes away", () => {
    stubApi({ "POST /api/upload": jsonResponse(READY, 202) });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:left");
    const revoke = vi.spyOn(URL, "revokeObjectURL");
    const { result, unmount } = renderHook(() => useAttachments());
    act(() => result.current.add(pdf()));
    unmount();
    expect(revoke).toHaveBeenCalledWith("blob:left");
  });

  it("hands ready files over without revoking them", async () => {
    stubApi({ "POST /api/upload": jsonResponse(READY, 202) });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:sent");
    const revoke = vi.spyOn(URL, "revokeObjectURL");
    const { result } = renderHook(() => useAttachments());
    act(() => result.current.add(pdf()));
    await waitFor(() => expect(result.current.readyIds).toEqual(["d1"]));
    let taken: readonly { previewUrl: string }[] = [];
    act(() => {
      taken = result.current.take();
    });
    expect(taken.map((item) => item.previewUrl)).toEqual(["blob:sent"]);
    expect(result.current.items).toHaveLength(0);
    expect(revoke).not.toHaveBeenCalled();
  });

  it("keeps a failed file in the list, since it was not sent", async () => {
    const failed = { ...READY, status: "failed", error_code: "ocr_failed" } as const;
    stubApi({ "POST /api/upload": jsonResponse(failed, 202) });
    const { result } = renderHook(() => useAttachments());
    act(() => result.current.add(pdf()));
    await waitFor(() => expect(result.current.items[0].document?.status).toBe("failed"));
    let taken: readonly unknown[] = [];
    act(() => {
      taken = result.current.take();
    });
    expect(taken).toHaveLength(0);
    expect(result.current.items).toHaveLength(1);
  });
});
