import { describe, expect, it } from "vitest";
import { decodeEvent } from "./events";

describe("decodeEvent", () => {
  it("accepts a well-formed event", () => {
    const data = '{"v":1,"run_id":"r","seq":1,"ts":"t","type":"run_stop"}';
    expect(decodeEvent(data)).toMatchObject({ kind: "event", event: { type: "run_stop" } });
  });

  it("reports invalid JSON instead of throwing", () => {
    expect(decodeEvent("{oops")).toEqual({ kind: "ignored", reason: "invalid_json" });
  });

  it("reports an unknown event type", () => {
    const data = '{"v":1,"run_id":"r","seq":1,"type":"hologram"}';
    expect(decodeEvent(data)).toEqual({ kind: "ignored", reason: "unsupported_event:hologram" });
  });

  it("rejects a newer schema version", () => {
    const data = '{"v":2,"run_id":"r","seq":1,"type":"run_stop"}';
    expect(decodeEvent(data).kind).toBe("ignored");
  });

  it("rejects non-object payloads", () => {
    expect(decodeEvent("[1]").kind).toBe("ignored");
    expect(decodeEvent("null").kind).toBe("ignored");
  });
});
