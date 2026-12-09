// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { consumeLoginError, readLoginError } from "./loginError";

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

describe("consumeLoginError", () => {
  afterEach(() => window.history.replaceState(null, "", "/"));

  it("returns the error and removes it from the URL, keeping other parameters", () => {
    window.history.replaceState(null, "", "/?login_error=state&a=1");
    expect(consumeLoginError()).toBe("state");
    expect(window.location.search).toBe("?a=1");
  });

  it("returns null and leaves the URL alone without the parameter", () => {
    window.history.replaceState(null, "", "/?a=1");
    expect(consumeLoginError()).toBeNull();
    expect(window.location.search).toBe("?a=1");
  });
});
