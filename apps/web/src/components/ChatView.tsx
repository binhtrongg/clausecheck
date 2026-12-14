import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { isConsentRequired } from "../api/errors";
import { meQuery } from "../api/queries";
import { useSession } from "../session/sessionContext";
import { useChat } from "../chat/chatContext";
import { useIsMobile } from "../hooks/use-mobile";
import { useCitationPanel } from "../hooks/useCitationPanel";
import { useRestoredDraft } from "../hooks/useRestoredDraft";
import { kindOfMime } from "../uploads/fileInfo";
import { useAttachments } from "../uploads/useAttachments";
import { brand } from "../brand";
import { ArticlePanel } from "./ArticlePanel";
import { AttachmentNote } from "./Attachments";
import { Composer } from "./Composer";
import { ConsentGate } from "./ConsentGate";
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
  const attachments = useAttachments();
  const panel = useCitationPanel();
  const isMobile = useIsMobile();
  const { turns, busy, conversationId } = state;
  const [draft, setDraft] = useRestoredDraft(turns, busy);
  const { clear: clearAttachments } = attachments;

  useEffect(() => {
    if (conversationId === null && turns.length === 0) clearAttachments();
  }, [conversationId, turns.length, clearAttachments]);

  // Sending needs an acceptance the server knows about; reading does not.
  const consented = useSession().me?.consent.accepted === true;
  const queryClient = useQueryClient();
  const uploadNeedsConsent = attachments.items.some((item) => isConsentRequired(item.uploadError));
  useEffect(() => {
    if (uploadNeedsConsent) void queryClient.invalidateQueries({ queryKey: meQuery.queryKey });
  }, [uploadNeedsConsent, queryClient]);

  const submit = (question: string) => {
    setDraft("");
    // The files move from the composer into the message they were sent with.
    const readyIds = attachments.readyIds;
    const sent = attachments.take().map(({ key, filename, mimeType, size, previewUrl }) => ({
      key,
      filename,
      kind: kindOfMime(mimeType),
      size,
      previewUrl,
      expired: false,
    }));
    void send(question, readyIds, sent);
  };

  return (
    <div className="flex min-h-0 flex-1">
      <h1 className="sr-only">Trợ lý hỏi đáp luật lao động</h1>
      {/* A container, so the avatar can hang in the margin by the chat width, not the window width. */}
      <section className="@container flex min-w-0 flex-1 flex-col" aria-label="Hội thoại">
        <Conversation aria-label="Nội dung hội thoại">
          <ConversationScrollReset resetKey={turns[0]?.id} />
          <ConversationContent className="mx-auto min-h-full w-full max-w-180 px-4 pt-10">
            {turns.length === 0 && (
              <EmptyState
                disabled={!consented || busy || attachments.hasPending}
                onPick={submit}
              />
            )}
            {turns.map((turn, index) => (
              <TurnView
                key={turn.id}
                turn={turn}
                isLast={index === turns.length - 1}
                canRetry={consented && !busy}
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
          <ConsentGate />
          <Composer
            canAsk={consented}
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
