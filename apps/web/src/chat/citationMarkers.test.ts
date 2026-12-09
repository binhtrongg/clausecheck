import { describe, expect, it } from "vitest";
import { citationsWithoutMarker, splitCitationMarkers } from "./citationMarkers";

const CITED = [{ law_id: "lao-dong-2019", article_no: 25, clause_no: null }];

describe("splitCitationMarkers", () => {
  it("turns a cited marker into a citation segment and keeps the rest of the text", () => {
    const segments = splitCitationMarkers("Xem [Điều 25] nhé.", CITED);
    expect(segments).toEqual([
      { kind: "text", text: "Xem " },
      { kind: "citation", text: "[Điều 25]", citation: CITED[0] },
      { kind: "text", text: " nhé." },
    ]);
  });

  it("leaves a marker as plain text when the server cited no such article", () => {
    expect(splitCitationMarkers("Xem [Điều 99].", CITED)).toEqual([
      { kind: "text", text: "Xem [Điều 99]." },
    ]);
  });

  it("loses no characters", () => {
    const text = "a [Điều 25] b [Điều 25] c [Điều 7] d";
    const joined = splitCitationMarkers(text, CITED)
      .map((segment) => segment.text)
      .join("");
    expect(joined).toBe(text);
  });

  it("returns nothing for empty text", () => {
    expect(splitCitationMarkers("", CITED)).toEqual([]);
  });
});

describe("citationsWithoutMarker", () => {
  const OTHER = { law_id: "lao-dong-2019", article_no: 36, clause_no: null };

  it("keeps only the citations the text does not mention inline", () => {
    expect(citationsWithoutMarker("Xem [Điều 25].", [...CITED, OTHER])).toEqual([OTHER]);
  });

  it("returns every citation when the text has no markers", () => {
    expect(citationsWithoutMarker("Không có dẫn chiếu.", CITED)).toEqual(CITED);
  });
});
