import { describe, expect, it } from "vitest";
import type { ConversationSummary } from "../api/types";
import { checkTitle, MAX_TITLE_CHARS, withTitle, type ListData } from "./titles";

function summary(id: string, title: string): ConversationSummary {
  return { id, title, preview: title, created_at: "t", updated_at: "t", expires_at: "t" };
}

const DATA: ListData = {
  pages: [
    { items: [summary("a", "Tên A"), summary("b", "Tên B")], next_cursor: "b" },
    { items: [summary("c", "Tên C")], next_cursor: null },
  ],
  pageParams: [null, "b"],
};

const titles = (data: ListData) => data.pages.flatMap((p) => p.items.map((i) => i.title));

describe("withTitle", () => {
  it("renames the conversation with that id, on any page, and nothing else", () => {
    const next = withTitle(DATA, { id: "c", title: "Mới" }, null);
    expect(titles(next)).toEqual(["Tên A", "Tên B", "Mới"]);
    // Pages that did not change are the same objects, so they do not re-render.
    expect(next.pages[0]).toBe(DATA.pages[0]);
  });

  it("leaves the list as it is for an id it does not have", () => {
    expect(withTitle(DATA, { id: "zzz", title: "Mới" }, null)).toBe(DATA);
  });

  it("leaves the list as it is when the name is already that one", () => {
    expect(withTitle(DATA, { id: "a", title: "Tên A" }, null)).toBe(DATA);
  });

  it("ignores a title for the conversation being edited by hand", () => {
    expect(withTitle(DATA, { id: "a", title: "Từ model" }, "a")).toBe(DATA);
  });

  it("still applies a title to another conversation while one is being edited", () => {
    expect(titles(withTitle(DATA, { id: "b", title: "Từ model" }, "a"))).toEqual([
      "Tên A",
      "Từ model",
      "Tên C",
    ]);
  });
});

describe("checkTitle", () => {
  it("trims, and refuses a name that is empty or only spaces", () => {
    expect(checkTitle("  Thử việc  ")).toEqual({ ok: true, title: "Thử việc" });
    expect(checkTitle("   ")).toEqual({ ok: false, reason: "empty" });
    expect(checkTitle("")).toEqual({ ok: false, reason: "empty" });
  });

  it("accepts exactly the limit and refuses one more", () => {
    expect(checkTitle("a".repeat(MAX_TITLE_CHARS)).ok).toBe(true);
    expect(checkTitle("a".repeat(MAX_TITLE_CHARS + 1))).toEqual({ ok: false, reason: "too_long" });
  });
});
