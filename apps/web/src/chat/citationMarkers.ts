/** One article, clause or point named by a marker. */
export interface MarkerRef {
  articleNo: number;
  clauseNo: string | null;
  point: string | null;
}

export type MarkerSegment =
  | { kind: "text"; text: string }
  | { kind: "marker"; text: string; refs: readonly MarkerRef[] };

const BRACKET = /\[([^[\]\n]*)\]/g;
// Between two full references: "Điều 40 và Điều 41", "Điều 5; Điều 6".
const PART_BREAK = /\s*(?:;|,|\sv[àÀ])\s*(?=Điều\s)/i;
const ARTICLE_LIST = /^Điều\s+(\d+(?:(?:\s*,\s*|\s+và\s+)\d+)+)$/i;
const CLAUSE = String.raw`\d+[a-zđ]?`;
const NEXT_CLAUSE = String.raw`(?:\s*,\s*|\s+và\s+)(?:khoản\s+)?${CLAUSE}`;
// The single form matches what the server accepts (apps/api/agent/citations.py).
const SINGLE = new RegExp(
  String.raw`^Điều\s+(\d+)(?:\s*,\s*khoản\s+(${CLAUSE}(?:${NEXT_CLAUSE})*))?` +
    String.raw`(?:\s*,\s*điểm\s+([a-zđ]))?$`,
  "i",
);
// An unfinished marker at the very end of streamed text: "[", "[Đi", "[Điều 4".
const OPEN_MARKER = /\[\s*(?:Đ(?:i(?:ề(?:u(?:\s[^[\]\n]{0,80})?)?)?)?)?$/i;

function parsePart(part: string): MarkerRef[] | null {
  const articles = ARTICLE_LIST.exec(part);
  if (articles !== null) {
    const numbers = articles[1].match(/\d+/g) ?? [];
    return numbers.map((number) => ({ articleNo: Number(number), clauseNo: null, point: null }));
  }
  const match = SINGLE.exec(part);
  if (match === null) return null;
  const [, article, clauses, point = null] = match;
  const clauseNos = clauses?.match(/\d+[a-zđ]?/gi) ?? [null];
  return clauseNos.map((clauseNo, index) => ({
    articleNo: Number(article),
    clauseNo,
    // A point belongs to the clause written right before it.
    point: index === clauseNos.length - 1 ? point : null,
  }));
}

function parseBody(body: string): MarkerRef[] | null {
  const refs: MarkerRef[] = [];
  for (const part of body.trim().split(PART_BREAK)) {
    const parsed = parsePart(part);
    if (parsed === null) return null;
    refs.push(...parsed);
  }
  return refs;
}

/** Splits text at "[Điều …]" markers. A bracket in any other wording stays part of the text. */
export function splitCitationMarkers(text: string): MarkerSegment[] {
  const segments: MarkerSegment[] = [];
  let cursor = 0;
  for (const match of text.matchAll(BRACKET)) {
    const refs = parseBody(match[1]);
    if (refs === null) continue;
    if (match.index > cursor) {
      segments.push({ kind: "text", text: text.slice(cursor, match.index) });
    }
    segments.push({ kind: "marker", text: match[0], refs });
    cursor = match.index + match[0].length;
  }
  if (cursor < text.length) segments.push({ kind: "text", text: text.slice(cursor) });
  return segments;
}

/** Holds back a marker that has not closed yet, so it never shows as raw text first. */
export function trimOpenMarker(text: string): string {
  return text.replace(OPEN_MARKER, "");
}
