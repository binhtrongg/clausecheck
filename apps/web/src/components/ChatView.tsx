import { useEffect, useRef, useState } from "react";
import type { Citation } from "../api/types";
import { useChat } from "../chat/chatContext";
import { ArticlePanel } from "./ArticlePanel";
import { Composer } from "./Composer";
import { TurnView } from "./TurnView";

export function ChatView() {
  const { state, send, cancel } = useChat();
  const [openCitation, setOpenCitation] = useState<Citation | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [state.turns]);

  return (
    <div className="chat-layout" data-panel={openCitation !== null}>
      <section className="chat" aria-label="Hội thoại">
        {state.turns.length === 0 && (
          <p className="chat-empty">Hãy đặt một câu hỏi về luật lao động.</p>
        )}
        {state.turns.map((turn) => (
          <TurnView key={turn.id} turn={turn} onOpenCitation={setOpenCitation} />
        ))}
        <div ref={endRef} />
        <Composer busy={state.busy} onSend={(question) => void send(question)} onCancel={cancel} />
      </section>
      {openCitation !== null && (
        <ArticlePanel citation={openCitation} onClose={() => setOpenCitation(null)} />
      )}
    </div>
  );
}
