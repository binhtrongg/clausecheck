import { useLayoutEffect, useRef, type FormEvent, type KeyboardEvent } from "react";
import { preloadMarkdown } from "./AnswerText";

interface Props {
  draft: string;
  onDraftChange: (draft: string) => void;
  busy: boolean;
  /** True while an attachment is still being processed. */
  blocked: boolean;
  onSend: (question: string) => void;
  onCancel: () => void;
}

export function Composer({ draft, onDraftChange, busy, blocked, onSend, onCancel }: Props) {
  const canSend = !busy && !blocked && draft.trim() !== "";
  const inputRef = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const input = inputRef.current;
    if (!input) return;
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 180)}px`;
  }, [draft]);

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    if (!canSend) return;
    onSend(draft.trim());
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter sends; Shift+Enter inserts a newline. Skip while an IME is composing.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <form className="composer" onSubmit={submit}>
      <label htmlFor="question" className="visually-hidden">
        Câu hỏi về luật lao động
      </label>
      <textarea
        ref={inputRef}
        id="question"
        value={draft}
        rows={2}
        placeholder="Nhập câu hỏi về luật lao động…"
        onFocus={() => { void preloadMarkdown().catch(() => {}); }}
        onChange={(event) => onDraftChange(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {busy ? (
        <button type="button" onClick={onCancel}>
          Dừng
        </button>
      ) : (
        <button type="submit" disabled={!canSend}>
          Gửi
        </button>
      )}
    </form>
  );
}
