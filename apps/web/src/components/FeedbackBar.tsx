import { useState } from "react";
import { describeHttpFailure } from "../chat/failureMessages";
import { MAX_NOTE_LENGTH, submitFeedback } from "../feedback/submitFeedback";

type Value = "up" | "down";
type Phase = "idle" | "sending" | "sent" | "failed";

/** Thumbs up/down for one assistant message, with an optional short note. */
export function FeedbackBar({ runId, initialFeedback = null }: { runId: string; initialFeedback?: Value | null }) {
  const [value, setValue] = useState<Value | null>(initialFeedback);
  const [note, setNote] = useState("");
  const [phase, setPhase] = useState<Phase>(initialFeedback === null ? "idle" : "sent");
  const [problem, setProblem] = useState<string | null>(null);

  const send = async (chosen: Value) => {
    setValue(chosen);
    setPhase("sending");
    setProblem(null);
    try {
      await submitFeedback({ run_id: runId, value: chosen, note: note.trim() || null });
      setPhase("sent");
    } catch (error) {
      setPhase("failed");
      setProblem(error instanceof Error ? describeHttpFailure(error) : null);
    }
  };

  return (
    <div className="feedback" role="group" aria-label="Đánh giá câu trả lời">
      {(["up", "down"] as const).map((choice) => (
        <button
          key={choice}
          type="button"
          aria-pressed={value === choice && phase === "sent"}
          disabled={phase === "sending"}
          onClick={() => void send(choice)}
          aria-label={choice === "up" ? "Câu trả lời hữu ích" : "Câu trả lời chưa tốt"}
        >
          {choice === "up" ? "👍" : "👎"}
        </button>
      ))}
      <label className="visually-hidden" htmlFor={`note-${runId}`}>
        Ghi chú (không bắt buộc)
      </label>
      <input
        id={`note-${runId}`}
        value={note}
        maxLength={MAX_NOTE_LENGTH}
        placeholder="Ghi chú (không bắt buộc, tối đa 500 ký tự)"
        onChange={(event) => setNote(event.target.value)}
      />
      {phase === "sent" && <span role="status">Đã gửi đánh giá. Cảm ơn bạn.</span>}
      {phase === "failed" && <span role="alert">{problem ?? "Không gửi được đánh giá."}</span>}
    </div>
  );
}
