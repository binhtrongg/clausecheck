import { useEffect } from "react";
import { useChat } from "../chat/chatContext";
import { useIsMobile } from "../hooks/use-mobile";
import { useCitationPanel } from "../hooks/useCitationPanel";
import { useRestoredDraft } from "../hooks/useRestoredDraft";
import { useSession } from "../session/sessionContext";
import { useAttachments } from "../uploads/useAttachments";
import { brand } from "../brand";
import { ArticlePanel } from "./ArticlePanel";
import { AttachmentNote } from "./Attachments";
import { Composer } from "./Composer";
import { EmptyState } from "./EmptyState";
import { SessionStatus } from "./SessionStatus";
import { TurnView } from "./TurnView";
import {
  Conversation,
  ConversationContent,
  ConversationScrollReset,
  ConversationScrollButton,
} from "./ai-elements/conversation";

export function ChatView() {
  const { state, send, cancel, retry } = useChat();
  const { setQuestionsRemaining } = useSession();
  const attachments = useAttachments();
  const panel = useCitationPanel();
  const isMobile = useIsMobile();
  const { turns, busy, conversationId } = state;
  const [draft, setDraft] = useRestoredDraft(turns, busy);
  const quota = turns[turns.length - 1]?.run.quotaRemaining ?? null;
  const { clear: clearAttachments } = attachments;

  useEffect(() => {
    if (quota !== null) setQuestionsRemaining(quota);
  }, [quota, setQuestionsRemaining]);

  useEffect(() => {
    if (conversationId === null && turns.length === 0) clearAttachments();
  }, [conversationId, turns.length, clearAttachments]);

  const submit = (question: string) => {
    setDraft("");
    void send(question, attachments.readyIds);
  };

  return (
    <div className="flex min-h-0 flex-1">
      <h1 className="sr-only">Trợ lý hỏi đáp luật lao động</h1>
      <section className="flex min-w-0 flex-1 flex-col" aria-label="Hội thoại">
        <Conversation aria-label="Nội dung hội thoại">
          <ConversationScrollReset resetKey={turns[0]?.id} />
          <ConversationContent className="mx-auto min-h-full w-full max-w-180 px-4 pt-10">
            {turns.length === 0 && (
              <EmptyState disabled={busy || attachments.hasPending} onPick={submit} />
            )}
            {turns.map((turn, index) => (
              <TurnView
                key={turn.id}
                turn={turn}
                isLast={index === turns.length - 1}
                canRetry={!busy}
                onRetry={() => void retry()}
                onOpenCitation={panel.open}
                registerChip={panel.registerChip}
              />
            ))}
          </ConversationContent>
          <ConversationScrollButton aria-label="Xuống cuối" />
        </Conversation>
        <div className="mx-auto flex w-full max-w-180 flex-col items-center gap-2 px-4 pb-4">
          {isMobile && (
            <SessionStatus className="w-full flex-row items-center justify-between rounded-lg bg-amber-50 px-3 py-2 text-amber-900" />
          )}
          <Composer
            draft={draft}
            onDraftChange={setDraft}
            busy={busy}
            attachments={attachments}
            onSend={submit}
            onCancel={cancel}
          />
          <div className="text-center text-xs text-muted-foreground">
            <p role="note">{brand.disclaimer}</p>
            <AttachmentNote />
          </div>
        </div>
      </section>
      {panel.openCitation !== null && (
        <ArticlePanel citation={panel.openCitation} onClose={panel.close} />
      )}
    </div>
  );
}
