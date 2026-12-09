import { describe, expect, it } from "vitest";
import { conversationIdFromPath, pathForConversation } from "./conversationRoute";

describe("conversation route", () => {
  it.each([
    ["/c/abc", "abc"],
    ["/c/abc/", "abc"],
    ["/c/a%20b", "a b"],
    ["/", null],
    ["/c/", null],
    ["/c/a/b", null],
    ["/other/abc", null],
    ["/c/%E0%A4%A", null],
  ])("reads %s as %s", (path, expected) => {
    expect(conversationIdFromPath(path)).toBe(expected);
  });

  it("round-trips an id that needs escaping", () => {
    expect(conversationIdFromPath(pathForConversation("a b/c"))).toBe("a b/c");
  });

  it("uses the root path for a conversation that has no id yet", () => {
    expect(pathForConversation(null)).toBe("/");
  });
});
