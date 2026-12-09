import { describe, expect, it } from "vitest";
import { chunkedStream, fixtureEvents, fixtureText } from "../testSupport/fixtures";
import { decodeEvent } from "./events";
import { SseParser, readSse, type SseMessage } from "./parser";

function parseAll(text: string): SseMessage[] {
  return new SseParser().push(text);
}

async function collect(stream: ReadableStream<Uint8Array>): Promise<SseMessage[]> {
  const messages: SseMessage[] = [];
  for await (const message of readSse(stream)) messages.push(message);
  return messages;
}

describe("SseParser", () => {
  it("reads event, id and data fields", () => {
    expect(parseAll("id: 7\nevent: block_stop\ndata: {}\n\n")).toEqual([
      { event: "block_stop", data: "{}", id: "7" },
    ]);
  });

  it("joins multi-line data with newlines", () => {
    expect(parseAll("data: a\ndata: b\n\n")[0].data).toBe("a\nb");
  });

  it("accepts LF, CRLF and CR line breaks", () => {
    for (const eol of ["\n", "\r\n", "\r"]) {
      expect(parseAll(`data: x${eol}${eol}`)).toHaveLength(1);
    }
  });

  it("ignores comment lines such as ping", () => {
    expect(parseAll(": ping\n\n")).toEqual([]);
  });

  it("does not emit a message that has no data", () => {
    expect(parseAll("id: 1\nevent: x\n\n")).toEqual([]);
  });

  it("drops an unterminated trailing message", () => {
    expect(parseAll("data: partial\n")).toEqual([]);
  });

  it("treats a CRLF split across chunks as one break", () => {
    const parser = new SseParser();
    const messages = [...parser.push("data: a\r"), ...parser.push("\n\r"), ...parser.push("\n")];
    expect(messages).toEqual([{ event: "message", data: "a", id: null }]);
  });

  it("resets the event name between messages", () => {
    const messages = parseAll("event: a\ndata: 1\n\ndata: 2\n\n");
    expect(messages.map((message) => message.event)).toEqual(["a", "message"]);
  });
});

describe("readSse", () => {
  it.each([1, 2, 3, 7, 64, 100000])(
    "yields the same events from %i-byte chunks as from the whole text",
    async (chunkBytes) => {
      for (const name of ["answer", "tools", "long", "upstream"] as const) {
        const messages = await collect(chunkedStream(fixtureText(name), chunkBytes));
        const events = messages.map((message) => {
          const decoded = decodeEvent(message.data);
          if (decoded.kind !== "event") throw new Error(decoded.reason);
          return decoded.event;
        });
        expect(events).toEqual(fixtureEvents(name));
      }
    },
  );

  it("keeps Vietnamese text intact when a character is split between chunks", async () => {
    const messages = await collect(chunkedStream("data: Điều 25 – thử việc\n\n", 1));
    expect(messages[0].data).toBe("Điều 25 – thử việc");
  });
});
