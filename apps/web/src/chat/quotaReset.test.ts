import { describe, expect, it } from "vitest";
import { nextQuotaReset } from "./quotaReset";

describe("nextQuotaReset", () => {
  it("is the next 00:00 UTC", () => {
    expect(nextQuotaReset(new Date("2026-03-10T17:45:00Z")).toISOString()).toBe(
      "2026-03-11T00:00:00.000Z",
    );
  });

  it("rolls over the end of a month and year", () => {
    expect(nextQuotaReset(new Date("2026-12-31T23:59:59Z")).toISOString()).toBe(
      "2027-01-01T00:00:00.000Z",
    );
  });

  it("moves to the following day exactly at midnight", () => {
    expect(nextQuotaReset(new Date("2026-03-10T00:00:00Z")).toISOString()).toBe(
      "2026-03-11T00:00:00.000Z",
    );
  });
});
