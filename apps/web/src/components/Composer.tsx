import type { FormEvent, KeyboardEvent } from "react";
import { ArrowUpIcon, SquareIcon } from "lucide-react";
import type { Attachments } from "../uploads/useAttachments";
import { preloadMarkdown } from "./AnswerText";
import { AttachButton, AttachmentList } from "./Attachments";
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupTextarea,
} from "@/components/ui/input-group";

interface Props {
  draft: string;
  onDraftChange: (draft: string) => void;
  /** False until the data notice is accepted. */
  canAsk: boolean;
  busy: boolean;
  attachments: Attachments;
  onSend: (question: string) => void;
  onCancel: () => void;
}

export function Composer(props: Props) {
  const { draft, onDraftChange, canAsk, busy, attachments, onSend, onCancel } = props;
  const canSend = canAsk && !busy && !attachments.hasPending && draft.trim() !== "";

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    if (canSend) onSend(draft.trim());
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter sends; Shift+Enter inserts a newline. Skip while an IME is composing.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <form className="w-full" onSubmit={submit}>
      <InputGroup className="rounded-2xl bg-background shadow-none">
        <AttachmentList attachments={attachments} />
        <label htmlFor="question" className="sr-only">
          Câu hỏi về luật lao động
        </label>
        <InputGroupTextarea
          id="question"
          className="max-h-44 min-h-0 px-4 pt-3 pb-1 text-base md:text-base"
          value={draft}
          rows={1}
          placeholder="Hỏi về luật lao động"
          // Preloading is an optimisation; if it fails the renderer loads on first use.
          onFocus={() => void preloadMarkdown().catch(() => undefined)}
          onChange={(event) => onDraftChange(event.target.value)}
          onKeyDown={onKeyDown}
        />
        <InputGroupAddon align="block-end" className="justify-between px-2 pb-2">
          <AttachButton attachments={attachments} />
          {busy ? (
            <InputGroupButton
              aria-label="Dừng"
              size="icon-sm"
              variant="default"
              className="size-9 rounded-full"
              onClick={onCancel}
            >
              <SquareIcon className="fill-current" />
            </InputGroupButton>
          ) : (
            <InputGroupButton
              type="submit"
              aria-label="Gửi"
              size="icon-sm"
              variant="default"
              className="size-9 rounded-full"
              disabled={!canSend}
            >
              <ArrowUpIcon />
            </InputGroupButton>
          )}
        </InputGroupAddon>
      </InputGroup>
    </form>
  );
}
