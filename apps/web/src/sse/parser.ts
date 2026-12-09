// Incremental parser for the text/event-stream wire format (WHATWG SSE).
// Written in-house instead of adding a dependency: the format is small, and the
// popular fetch-based libraries add weight we do not need (no reconnect, GET, retry).

export interface SseMessage {
  /** Value of the `event:` field; "message" when absent. */
  event: string;
  data: string;
  id: string | null;
}

const DEFAULT_EVENT = "message";

export class SseParser {
  private buffer = "";
  private event = DEFAULT_EVENT;
  private dataLines: string[] = [];
  private id: string | null = null;
  // A chunk may end between "\r" and "\n"; hold the "\r" so the pair is one break.
  private pendingCarriageReturn = false;

  /** Feed decoded text; returns every message completed by this chunk. */
  push(chunk: string): SseMessage[] {
    let text = this.buffer + chunk;
    this.buffer = "";
    if (this.pendingCarriageReturn && text.startsWith("\n")) text = text.slice(1);
    this.pendingCarriageReturn = false;

    const messages: SseMessage[] = [];
    let start = 0;
    for (let index = 0; index < text.length; index++) {
      const char = text[index];
      if (char !== "\n" && char !== "\r") continue;
      const isCrLf = char === "\r" && text[index + 1] === "\n";
      const atEnd = index === text.length - 1;
      if (char === "\r" && atEnd) this.pendingCarriageReturn = true;
      const message = this.handleLine(text.slice(start, index));
      if (message) messages.push(message);
      if (isCrLf) index++;
      start = index + 1;
    }
    this.buffer = text.slice(start);
    return messages;
  }

  /** A dangling message without the final blank line is dropped, as the spec says. */
  private handleLine(line: string): SseMessage | null {
    if (line === "") return this.dispatch();
    if (line.startsWith(":")) return null; // comment, used for ping
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    this.applyField(field, value);
    return null;
  }

  private applyField(field: string, value: string): void {
    if (field === "event") this.event = value || DEFAULT_EVENT;
    else if (field === "data") this.dataLines.push(value);
    else if (field === "id" && !value.includes("\0")) this.id = value;
    // "retry" and unknown fields are intentionally ignored: we never reconnect.
  }

  private dispatch(): SseMessage | null {
    const hadData = this.dataLines.length > 0;
    const message = { event: this.event, data: this.dataLines.join("\n"), id: this.id };
    this.event = DEFAULT_EVENT;
    this.dataLines = [];
    return hadData ? message : null;
  }
}

/** Decode a byte stream into SSE messages, handling multi-byte characters split across chunks. */
export async function* readSse(body: ReadableStream<Uint8Array>): AsyncGenerator<SseMessage> {
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8");
  const parser = new SseParser();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      yield* parser.push(decoder.decode(value, { stream: true }));
    }
    yield* parser.push(decoder.decode());
  } finally {
    reader.releaseLock();
  }
}
