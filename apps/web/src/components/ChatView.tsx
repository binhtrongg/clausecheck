import { useEffect, useRef, useState } from "react";
import type { Citation } from "../api/types";
import { useChat } from "../chat/chatContext";
import { isSaved } from "../chat/turns";
import { useSession } from "../session/sessionContext";
import { useAttachments } from "../uploads/useAttachments";
import { ArticlePanel } from "./ArticlePanel";
import { AttachmentBar } from "./AttachmentBar";
import { Composer } from "./Composer";
import { TurnView } from "./TurnView";

export function ChatView() {
  const { state, send, cancel, retry } = useChat();
  const { setQuestionsRemaining } = useSession();
  const attachments = useAttachments();
  const [draft, setDraft] = useState("");
  const [openCitation, setOpenCitation] = useState<Citation | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const restoredTurnRef = useRef<string | null>(null);
  const { turns, busy, conversationId } = state;
  const lastTurn = turns[turns.length - 1];
  const quota = lastTurn?.run.quotaRemaining ?? null;
  const { clear: clearAttachments } = attachments;

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [turns]);

  useEffect(() => {
    if (quota !== null) setQuestionsRemaining(quota);
  }, [quota, setQuestionsRemaining]);

  // A turn the server did not store (quota, guard, HTTP rejection) would vanish on reload,
  // so its text goes back to the composer for editing and resending.
  useEffect(() => {
    if (busy || lastTurn === undefined || isSaved(lastTurn)) return;
    if (restoredTurnRef.current === lastTurn.id) return;
    restoredTurnRef.current = lastTurn.id;
    setDraft((current) => (current === "" ? lastTurn.question : current));
  }, [busy, lastTurn]);

  useEffect(() => {
    if (conversationId === null && turns.length === 0) clearAttachments();
  }, [conversationId, turns.length, clearAttachments]);

  const submit = (question: string) => {
    setDraft("");
    void send(question, attachments.readyIds);
  };

  return (
    <div className="chat-layout" data-panel={openCitation !== null}>
      <section className="chat" aria-label="Hội thoại">
        {turns.length === 0 && (
          <p className="chat-empty">Hãy đặt một câu hỏi về luật lao động.</p>
        )}
        {turns.map((turn, index) => (
          <TurnView
            key={turn.id}
            turn={turn}
            isLast={index === turns.length - 1}
            canRetry={!busy}
            onRetry={() => void retry()}
            onOpenCitation={setOpenCitation}
          />
        ))}
        <div ref={endRef} />
        <AttachmentBar attachments={attachments} />
        <Composer
          draft={draft}
          onDraftChange={setDraft}
          busy={busy}
          blocked={attachments.hasPending}
          onSend={submit}
          onCancel={cancel}
        />
      </section>
      {openCitation !== null && (
        <ArticlePanel citation={openCitation} onClose={() => setOpenCitation(null)} />
      )}
    </div>
  );
}
