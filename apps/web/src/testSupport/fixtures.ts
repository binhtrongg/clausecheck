import { decodeEvent } from "../sse/events";
import { SseParser } from "../sse/parser";
import type { Event } from "../api/types";

// Recorded wire captures from the API contract (CRLF, ids, ping comments).
const files = import.meta.glob<string>("../../../api/contract/fixtures/*.sse", {
  query: "?raw",
  import: "default",
  eager: true,
});

export type FixtureName = "answer" | "blocked" | "budget" | "long" | "quota" | "tools" | "upstream";

export function fixtureText(name: FixtureName): string {
  const entry = Object.entries(files).find(([path]) => path.endsWith(`/${name}.sse`));
  if (entry === undefined) throw new Error(`Missing fixture ${name}`);
  return entry[1];
}

export function fixtureEvents(name: FixtureName): Event[] {
  const events: Event[] = [];
  for (const message of new SseParser().push(fixtureText(name))) {
    const decoded = decodeEvent(message.data);
    if (decoded.kind !== "event") throw new Error(`Fixture ${name}: ${decoded.reason}`);
    events.push(decoded.event);
  }
  return events;
}

/** A byte stream that delivers the text in chunks of the given size. */
export function chunkedStream(text: string, chunkBytes: number): ReadableStream<Uint8Array> {
  const bytes = new TextEncoder().encode(text);
  let offset = 0;
  return new ReadableStream<Uint8Array>({
    pull(controller) {
      if (offset >= bytes.length) {
        controller.close();
        return;
      }
      controller.enqueue(bytes.slice(offset, offset + chunkBytes));
      offset += chunkBytes;
    },
  });
}
