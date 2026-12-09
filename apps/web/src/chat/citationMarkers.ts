import type { Citation } from "../api/types";

export type AnswerSegment =
  | { kind: "text"; text: string }
  | { kind: "citation"; text: string; citation: Citation };

const MARKER = /\[Điều (\d+)\]/g;

/**
 * Splits answer text at "[Điều N]" markers. A marker becomes a link only when a citation
 * block for that article exists, so the panel never opens an article the server did not cite.
 */
export function splitCitationMarkers(
  text: string,
  citations: readonly Citation[],
): AnswerSegment[] {
  const segments: AnswerSegment[] = [];
  let cursor = 0;
  for (const match of text.matchAll(MARKER)) {
    const citation = citations.find((item) => item.article_no === Number(match[1]));
    if (citation === undefined) continue;
    if (match.index > cursor) {
      segments.push({ kind: "text", text: text.slice(cursor, match.index) });
    }
    segments.push({ kind: "citation", text: match[0], citation });
    cursor = match.index + match[0].length;
  }
  if (cursor < text.length) segments.push({ kind: "text", text: text.slice(cursor) });
  return segments;
}

/** Citations the text does not mark inline; they are listed separately so none is lost. */
export function citationsWithoutMarker(
  text: string,
  citations: readonly Citation[],
): Citation[] {
  const marked = new Set(
    splitCitationMarkers(text, citations).flatMap((segment) =>
      segment.kind === "citation" ? [segment.citation] : [],
    ),
  );
  return citations.filter((citation) => !marked.has(citation));
}
