import { splitCitationMarkers } from "../chat/citationMarkers";

export const MARKER_TAG = "cite-marker";
// Markers inside these stay as written: code is quoted text, and a chip cannot sit in a link.
const VERBATIM = new Set(["a", "code", "pre"]);

interface TextNode {
  type: "text";
  value: string;
}

interface ElementNode {
  type: "element";
  tagName: string;
  properties: Record<string, string>;
  children: HastNode[];
}

type HastNode =
  | TextNode
  | ElementNode
  | { type: "root"; children: HastNode[] }
  | { type: "comment" | "doctype" };

function splitText(node: TextNode): HastNode[] {
  return splitCitationMarkers(node.value).map((segment) =>
    segment.kind === "text"
      ? { type: "text", value: segment.text }
      : {
          type: "element",
          tagName: MARKER_TAG,
          properties: {},
          children: [{ type: "text", value: segment.text }],
        },
  );
}

function mark(node: HastNode): void {
  if (node.type !== "element" && node.type !== "root") return;
  if (node.type === "element" && VERBATIM.has(node.tagName)) return;
  node.children = node.children.flatMap((child) => {
    if (child.type === "text") return splitText(child);
    mark(child);
    return [child];
  });
}

/** Wraps every citation marker in an element, wherever it sits: lists, tables, bold text. */
export function rehypeCitations() {
  return mark;
}
