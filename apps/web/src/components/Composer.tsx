import { useState, type FormEvent, type KeyboardEvent } from "react";

interface Props {
  busy: boolean;
  onSend: (question: string) => void;
  onCancel: () => void;
}

export function Composer({ busy, onSend, onCancel }: Props) {
  const [draft, setDraft] = useState("");
  const canSend = !busy && draft.trim() !== "";

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    if (!canSend) return;
    onSend(draft.trim());
    setDraft("");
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
        id="question"
        value={draft}
        rows={2}
        placeholder="Nhập câu hỏi về luật lao động…"
        onChange={(event) => setDraft(event.target.value)}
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
