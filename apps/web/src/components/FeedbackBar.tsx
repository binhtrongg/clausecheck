import { useState } from "react";
import { ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import { describeHttpFailure } from "../chat/failureMessages";
import { MAX_NOTE_LENGTH, submitFeedback } from "../feedback/submitFeedback";
import { MessageAction, MessageActions } from "./ai-elements/message";
import { Input } from "@/components/ui/input";

type Value = "up" | "down";
type Phase = "idle" | "sending" | "sent" | "failed";

const CHOICES = [
  { value: "up", label: "Câu trả lời hữu ích", Icon: ThumbsUpIcon },
  { value: "down", label: "Câu trả lời chưa tốt", Icon: ThumbsDownIcon },
] as const;

interface Props {
  runId: string;
  initialFeedback?: Value | null;
}

/** Thumbs up/down for one assistant message, with an optional short note. */
export function FeedbackBar({ runId, initialFeedback = null }: Props) {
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
    <MessageActions role="group" aria-label="Đánh giá câu trả lời" className="flex-wrap">
      {CHOICES.map(({ value: choice, label, Icon }) => (
        <MessageAction
          key={choice}
          label={label}
          aria-pressed={value === choice && phase === "sent"}
          disabled={phase === "sending"}
          onClick={() => void send(choice)}
          className="aria-pressed:bg-accent aria-pressed:text-foreground"
        >
          <Icon />
        </MessageAction>
      ))}
      <label className="sr-only" htmlFor={`note-${runId}`}>
        Ghi chú (không bắt buộc)
      </label>
      <Input
        id={`note-${runId}`}
        className="h-8 w-56 border-0 bg-transparent text-sm shadow-none"
        value={note}
        maxLength={MAX_NOTE_LENGTH}
        placeholder="Ghi chú (không bắt buộc)"
        onChange={(event) => setNote(event.target.value)}
      />
      {phase === "sent" && (
        <span role="status" className="text-sm text-muted-foreground">
          Đã gửi đánh giá. Cảm ơn bạn.
        </span>
      )}
      {phase === "failed" && (
        <span role="alert" className="text-sm text-destructive">
          {problem ?? "Không gửi được đánh giá."}
        </span>
      )}
    </MessageActions>
  );
}
