// @vitest-environment jsdom
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useBriefFlag } from "./useBriefFlag";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("useBriefFlag", () => {
  it("is false while inactive", () => {
    const { result } = renderHook(() => useBriefFlag(false, 1000));
    expect(result.current).toBe(false);
  });

  it("is true right away and turns off once the duration has passed", () => {
    const { result } = renderHook(() => useBriefFlag(true, 1000));
    expect(result.current).toBe(true);
    act(() => vi.advanceTimersByTime(1000));
    expect(result.current).toBe(false);
  });
});
