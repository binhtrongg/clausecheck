import { describe, expect, it } from "vitest";
import { ARTICLE_25, GUEST } from "../testSupport/mockApi";
import { ContractError, parseArticle, parseMe } from "./contract";

describe("contract parsers", () => {
  it("accepts a body that matches the schema", () => {
    expect(parseMe(GUEST)).toEqual(GUEST);
    expect(parseArticle(ARTICLE_25)).toEqual(ARTICLE_25);
  });

  it("rejects a body with a missing required field", () => {
    expect(() => parseMe({ kind: "guest" })).toThrow(ContractError);
  });

  it("rejects a body with the wrong type", () => {
    const wrong = { ...GUEST, quota: { questions_remaining: "5", uploads_remaining: 0 } };
    expect(() => parseMe(wrong)).toThrow(ContractError);
  });

  it("does not echo the response body in the error", () => {
    expect(() => parseMe({ secret: "token-123" })).toThrow(/"Me" contract$/);
  });
});
