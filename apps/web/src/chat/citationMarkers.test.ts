import { describe, expect, it } from "vitest";
import { splitCitationMarkers, trimOpenMarker, type MarkerRef } from "./citationMarkers";

function ref(articleNo: number, clauseNo: string | null = null, point: string | null = null) {
  return { articleNo, clauseNo, point } satisfies MarkerRef;
}

describe("splitCitationMarkers", () => {
  it.each([
    ["[Điều 25]", [ref(25)]],
    ["[Điều 46, khoản 1]", [ref(46, "1")]],
    ["[điều 46, Khoản 1]", [ref(46, "1")]],
    ["[ Điều 36 , khoản 1a ]", [ref(36, "1a")]],
    ["[Điều 35, khoản 2, điểm đ]", [ref(35, "2", "đ")]],
    ["[Điều 35, điểm a]", [ref(35, null, "a")]],
    ["[Điều 42, khoản 1, 2]", [ref(42, "1"), ref(42, "2")]],
    ["[Điều 42, khoản 1 và khoản 3]", [ref(42, "1"), ref(42, "3")]],
    ["[Điều 40 và 41]", [ref(40), ref(41)]],
    ["[Điều 46 và Điều 47]", [ref(46), ref(47)]],
    ["[Điều 46, khoản 1; Điều 47, khoản 2]", [ref(46, "1"), ref(47, "2")]],
  ])("reads %s", (marker, refs) => {
    expect(splitCitationMarkers(`Xem ${marker} nhé.`)).toEqual([
      { kind: "text", text: "Xem " },
      { kind: "marker", text: marker, refs },
      { kind: "text", text: " nhé." },
    ]);
  });

  it.each([
    "Điều 5 của hợp đồng quy định lương 12 triệu.",
    "[Điều 5 của hợp đồng]",
    "[Điều 46 khoản 1]",
    "[Điều]",
    "[khoản 1]",
    "[PHONE_1] và [1]",
  ])("leaves %s as text", (text) => {
    expect(splitCitationMarkers(text)).toEqual([{ kind: "text", text }]);
  });

  it("does not take numbers outside the brackets", () => {
    const refs = splitCitationMarkers("Điều 5 của hợp đồng trái [Điều 17], phạt 20 triệu.").flatMap(
      (segment) => (segment.kind === "marker" ? segment.refs : []),
    );
    expect(refs).toEqual([ref(17)]);
  });

  it("loses no characters", () => {
    const text = "a [Điều 25] b [Điều 40 và 41] c [Điều x] d";
    const joined = splitCitationMarkers(text)
      .map((segment) => segment.text)
      .join("");
    expect(joined).toBe(text);
  });

  it("returns nothing for empty text", () => {
    expect(splitCitationMarkers("")).toEqual([]);
  });
});

describe("trimOpenMarker", () => {
  it.each(["[", "[Đ", "[Điề", "[Điều", "[Điều 4", "[Điều 46, kho", "[Điều 42, khoản 1, "])(
    "holds back the unfinished %s",
    (tail) => {
      expect(trimOpenMarker(`Xem ${tail}`)).toBe("Xem ");
    },
  );

  it.each(["Xem [Điều 4]", "Xem [PHONE_1", "Xem [liên kết", "Xem [Điềux", "Điều 4"])(
    "keeps %s",
    (text) => {
      expect(trimOpenMarker(text)).toBe(text);
    },
  );
});
