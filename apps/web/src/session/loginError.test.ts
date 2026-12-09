import { describe, expect, it } from "vitest";
import { readLoginError } from "./loginError";

describe("readLoginError", () => {
  it.each([["?login_error=state", "state"], ["?x=1&login_error=provider", "provider"]])(
    "reads %s",
    (search, expected) => expect(readLoginError(search)).toBe(expected),
  );

  it("ignores unknown values and a missing parameter", () => {
    expect(readLoginError("?login_error=other")).toBeNull();
    expect(readLoginError("")).toBeNull();
  });
});
