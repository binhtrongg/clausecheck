import { describe, expect, it } from "vitest";
import { formatFileSize, kindOfMime, truncateMiddle } from "./fileInfo";

describe("fileInfo", () => {
  it("writes sizes with a decimal comma", () => {
    expect(formatFileSize(1536)).toBe("1,5 KB");
    expect(formatFileSize(2.5 * 1024 * 1024)).toBe("2,5 MB");
    expect(formatFileSize(0)).toBe("0,0 KB");
  });

  it("cuts a long name in the middle and keeps the extension", () => {
    const long = "Hop-dong-lao-dong-nguyen-van-a-2026-ban-cuoi.pdf";
    const cut = truncateMiddle(long);
    expect(cut.length).toBeLessThan(long.length);
    expect(cut.endsWith("ban-cuoi.pdf".slice(-8))).toBe(true);
    expect(cut).toContain("…");
  });

  it("leaves a short name alone", () => {
    expect(truncateMiddle("hd.pdf")).toBe("hd.pdf");
  });

  it("tells the kind of a file from its MIME type", () => {
    expect(kindOfMime("image/png")).toBe("image");
    expect(kindOfMime("application/pdf")).toBe("pdf");
    expect(kindOfMime("text/plain")).toBeNull();
  });
});
