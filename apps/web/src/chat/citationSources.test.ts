import { describe, expect, it } from "vitest";
import {
  articlesWithoutMarker,
  refLabel,
  resolveRef,
  sourcesOf,
  type CitationSources,
} from "./citationSources";
import { initialRunState } from "./runState";

const LAW = "lao-dong-2019";

function cite(article_no: number, clause_no: string | null = null) {
  return { law_id: LAW, article_no, clause_no };
}

function sources(changes: Partial<CitationSources> = {}): CitationSources {
  return { citations: [cite(42, "1")], unverified: new Set([99]), phase: "complete", ...changes };
}

function ref(articleNo: number, clauseNo: string | null = null) {
  return { articleNo, clauseNo, point: null };
}

describe("resolveRef", () => {
  it("opens the clause the marker names when the article is verified", () => {
    expect(resolveRef(ref(42, "3"), true, sources())).toEqual({
      kind: "verified",
      citation: cite(42, "3"),
    });
  });

  it("marks what the server flagged, also while streaming", () => {
    expect(resolveRef(ref(99), true, sources({ phase: "streaming" })).kind).toBe("unverified");
  });

  it("marks a single reference without a block once the answer is complete", () => {
    expect(resolveRef(ref(7), true, sources({ unverified: new Set() })).kind).toBe("unverified");
  });

  it("waits while streaming and claims nothing about a grouped or stopped answer", () => {
    expect(resolveRef(ref(7), true, sources({ phase: "streaming" })).kind).toBe("pending");
    expect(resolveRef(ref(7), false, sources()).kind).toBe("unchecked");
    expect(resolveRef(ref(7), true, sources({ phase: "stopped" })).kind).toBe("unchecked");
  });
});

describe("sourcesOf", () => {
  it("never verifies a stored answer beyond what was stored", () => {
    const stored = {
      runId: "r",
      content: "[Điều 99]",
      citations: [],
      status: "complete",
      feedback: null,
    } as const;
    const result = sourcesOf({ run: initialRunState, stored });
    expect(resolveRef(ref(99), true, result).kind).toBe("unverified");
  });
});

describe("refLabel", () => {
  it("names the article, clause and point", () => {
    expect(refLabel({ articleNo: 35, clauseNo: "2", point: "b" })).toBe(
      "Điều 35 · khoản 2 · điểm b",
    );
  });
});

describe("articlesWithoutMarker", () => {
  const six = ["1", "2", "3", "4", "5", "6"].map((clause) => cite(42, clause));

  it("shows one entry per article with its clauses as a range", () => {
    const groups = articlesWithoutMarker("", [...six, cite(46)]);
    expect(groups.map((group) => group.label)).toEqual(["Điều 42 (khoản 1–6)", "Điều 46"]);
    expect(groups[0].citation).toEqual(cite(42));
  });

  it("lists separate clauses and opens the only one", () => {
    const groups = articlesWithoutMarker("", [cite(35, "3"), cite(35, "1"), cite(46, "2")]);
    expect(groups.map((group) => group.label)).toEqual([
      "Điều 35 (khoản 1, 3)",
      "Điều 46 (khoản 2)",
    ]);
    expect(groups[1].citation.clause_no).toBe("2");
  });

  it("leaves out every article the text marks inline, in any form", () => {
    const text = "[Điều 42, khoản 1, 2] và [Điều 46 và 47]";
    expect(articlesWithoutMarker(text, [...six, cite(46), cite(47), cite(50)])).toHaveLength(1);
  });
});
