import { describe, expect, it } from "vitest";
import type { Conversation, Message } from "../api/types";
import { conversationToTurns } from "./storedTurns";

function message(id: string, role: Message["role"], content: string): Message {
  return {
    id,
    role,
    content,
    run_id: `run-${id}`,
    status: "complete",
    created_at: "t",
    feedback: null,
    citations: role === "assistant" ? [{ law_id: "l", article_no: 25, clause_no: null }] : [],
  };
}

function conversation(messages: Message[]): Conversation {
  return {
    id: "c",
    messages,
    title: "",
    preview: "",
    running: false,
    created_at: "t",
    updated_at: "t",
    expires_at: "t",
  };
}

describe("conversationToTurns", () => {
  it("pairs each question with its answer and keeps citations and run id", () => {
    const turns = conversationToTurns(
      conversation([message("1", "user", "hỏi 1"), message("2", "assistant", "đáp 1"),
        message("3", "user", "hỏi 2"), message("4", "assistant", "đáp 2")]),
    );
    expect(turns.map((turn) => [turn.question, turn.stored?.content])).toEqual([
      ["hỏi 1", "đáp 1"],
      ["hỏi 2", "đáp 2"],
    ]);
    expect(turns[0].stored).toMatchObject({ runId: "run-2", citations: [{ article_no: 25 }] });
  });

  it("keeps a question that has no answer yet", () => {
    const turns = conversationToTurns(conversation([message("1", "user", "hỏi")]));
    expect(turns).toHaveLength(1);
    expect(turns[0].stored).toBeNull();
  });

  it("keeps feedback from a restored assistant message", () => {
    const answer = { ...message("2", "assistant", "đáp"), feedback: "down" as const };
    const turns = conversationToTurns(conversation([message("1", "user", "hỏi"), answer]));
    expect(turns[0].stored?.feedback).toBe("down");
  });

  it("keeps an answer that has no question before it", () => {
    const turns = conversationToTurns(conversation([message("1", "assistant", "đáp")]));
    expect(turns).toHaveLength(1);
    expect(turns[0]).toMatchObject({ question: "", stored: { content: "đáp" } });
  });

  it("loses no message", () => {
    const messages = [message("1", "user", "a"), message("2", "user", "b"),
      message("3", "assistant", "c"), message("4", "assistant", "d")];
    const turns = conversationToTurns(conversation(messages));
    const kept = turns.flatMap((turn) => [turn.question, turn.stored?.content]).filter(Boolean);
    expect(kept.sort()).toEqual(["a", "b", "c", "d"]);
  });

  it("takes the files of a question from the API, with no blob and the expired flag", () => {
    const question: Message = {
      ...message("1", "user", "hỏi"),
      attachments: [
        { id: "d1", name: "a.pdf", kind: "pdf", size_bytes: 1536, status: "available" },
        { id: "d2", name: null, kind: null, size_bytes: null, status: "expired" },
      ],
    };
    const [turn] = conversationToTurns(conversation([question, message("2", "assistant", "đáp")]));
    expect(turn.attachments).toEqual([
      { key: "d1", filename: "a.pdf", kind: "pdf", size: 1536, previewUrl: null, expired: false },
      { key: "d2", filename: null, kind: null, size: null, previewUrl: null, expired: true },
    ]);
  });

  it("gives a message without the field, or an answer, no files", () => {
    const answer: Message = { ...message("2", "assistant", "đáp"), attachments: [] };
    const [turn] = conversationToTurns(conversation([message("1", "user", "hỏi"), answer]));
    expect(turn.attachments).toEqual([]);
  });
});
