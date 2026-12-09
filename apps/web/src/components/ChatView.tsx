import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Citation } from "../api/types";
import { useChat } from "../chat/chatContext";
import { isSaved } from "../chat/turns";
import { useSession } from "../session/sessionContext";
import { useAttachments } from "../uploads/useAttachments";
import { ArticlePanel } from "./ArticlePanel";
import { AttachmentBar } from "./AttachmentBar";
import { Composer } from "./Composer";
import { TurnView } from "./TurnView";
import { brand } from "../brand";

const suggestions = ["Thời gian thử việc tối đa là bao lâu?", "Khi nào người lao động được nghỉ phép năm?", "Tôi cần báo trước bao lâu khi nghỉ việc?"];

export function ChatView() {
  const { state, send, cancel, retry } = useChat();
  const { setQuestionsRemaining } = useSession();
  const attachments = useAttachments();
  const [draft, setDraft] = useState("");
  const [openCitation, setOpenCitation] = useState<Citation | null>(null);
  const citationFocus = useRef<{ element: HTMLElement; turn: Element | null; text: string | null; className: string } | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const restoredTurnRef = useRef<string | null>(null);
  const followRef = useRef(true);
  const scrollPositions = useRef(new Map<string, number>());
  const [awayFromBottom, setAwayFromBottom] = useState(false);
  const { turns, busy, conversationId } = state;
  const lastTurn = turns[turns.length - 1];
  const quota = lastTurn?.run.quotaRemaining ?? null;
  const { clear: clearAttachments } = attachments;

  const showCitation = useCallback((citation: Citation) => {
    const active = document.activeElement;
    if (active instanceof HTMLElement) citationFocus.current = { element: active, turn: active.closest(".turn"), text: active.textContent, className: active.className };
    setOpenCitation(citation);
  }, []);
  const closeCitation = useCallback(() => {
    setOpenCitation(null);
    requestAnimationFrame(() => {
      const saved = citationFocus.current;
      if (!saved) return;
      const replacement = saved.element.isConnected ? saved.element : [...(saved.turn?.querySelectorAll("button") ?? [])].find((button) => button.textContent === saved.text && button.className === saved.className);
      replacement?.focus();
      citationFocus.current = null;
    });
  }, []);

  const conversationKey = conversationId ?? "new";
  useLayoutEffect(() => {
    const element = scrollRef.current;
    if (!element) return;
    const positions = scrollPositions.current;
    const previous = positions.get(conversationKey);
    element.scrollTop = previous ?? 0;
    const nearBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 96;
    followRef.current = previous === undefined || nearBottom;
  }, [conversationKey]);

  useLayoutEffect(() => {
    const element = scrollRef.current;
    if (turns.length > 0 && followRef.current && element) element.scrollTop = element.scrollHeight;
  }, [turns]);

  useEffect(() => {
    const content = contentRef.current;
    if (!content || turns.length === 0 || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      const element = scrollRef.current;
      if (followRef.current && element) element.scrollTop = element.scrollHeight;
    });
    observer.observe(content);
    return () => observer.disconnect();
  }, [turns.length]);

  const onScroll = () => {
    const element = scrollRef.current;
    if (!element) return;
    const nearBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 96;
    scrollPositions.current.set(conversationKey, element.scrollTop);
    followRef.current = nearBottom;
    setAwayFromBottom(!nearBottom);
  };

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
    followRef.current = true;
    setDraft("");
    void send(question, attachments.readyIds);
  };

  return (
    <div className="chat-layout" data-panel={openCitation !== null}>
      <section className="chat" aria-label="Hội thoại">
        <div className="chat-thread" ref={scrollRef} onScroll={onScroll} tabIndex={0} role="region" aria-label="Nội dung hội thoại">
        <div className="chat-thread-content" ref={contentRef}>
        {turns.length === 0 && (
          <div className="chat-empty">
            <div className="mascot-placeholder" aria-hidden="true">Đ</div>
            <p className="empty-eyebrow">TRỢ LÝ TRA CỨU LUẬT LAO ĐỘNG</p>
            <h2>{brand.greeting}</h2>
            <p>Hãy kể tôi nghe điều bạn muốn tìm hiểu về công việc.</p>
            <div className="suggestions" aria-label="Câu hỏi gợi ý">{suggestions.map((question) => <button key={question} type="button" disabled={busy || attachments.hasPending} onClick={() => submit(question)}>{question} <span aria-hidden="true">↗</span></button>)}</div>
            <p className="empty-disclaimer">{brand.disclaimer}</p>
          </div>
        )}
        {turns.map((turn, index) => (
          <TurnView
            key={turn.id}
            turn={turn}
            isLast={index === turns.length - 1}
            canRetry={!busy}
            onRetry={() => void retry()}
            onOpenCitation={showCitation}
          />
        ))}
        </div></div>
        {awayFromBottom && <button className="scroll-to-bottom" type="button" onClick={() => { const element = scrollRef.current; followRef.current = true; if (element) element.scrollTop = element.scrollHeight; setAwayFromBottom(false); }}>↓ Xuống cuối</button>}
        <div className="chat-controls">
        <AttachmentBar attachments={attachments} />
        <Composer
          draft={draft}
          onDraftChange={setDraft}
          busy={busy}
          blocked={attachments.hasPending}
          onSend={submit}
          onCancel={cancel}
        />
        </div>
      </section>
      {openCitation !== null && (
        <ArticlePanel citation={openCitation} onClose={closeCitation} />
      )}
    </div>
  );
}
