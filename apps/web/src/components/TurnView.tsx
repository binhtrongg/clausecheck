import type { Citation } from "../api/types";
import { describeHttpFailure } from "../chat/failureMessages";
import { answerText, citations, outcome } from "../chat/selectors";
import { isSaved, type Turn } from "../chat/turns";
import { AnswerText } from "./AnswerText";
import { CitationList } from "./CitationList";
import { Timeline } from "./Timeline";

interface Props {
  turn: Turn;
  onOpenCitation: (citation: Citation) => void;
}

const OUTCOME_NOTE: Record<string, string> = {
  partial: "Câu trả lời bị gián đoạn giữa chừng.",
  cancelled: "Bạn đã dừng câu trả lời này.",
  interrupted: "Mất kết nối. Mở lại hội thoại để xem phần đã lưu.",
};

function Problem({ turn }: { turn: Turn }) {
  const { run, failure } = turn;
  const message = failure !== null ? describeHttpFailure(failure) : run.error?.message;
  const result = outcome(run);
  const note = result === null ? undefined : OUTCOME_NOTE[result];
  return (
    <>
      {message !== undefined && <p role="alert" className="turn-error">{message}</p>}
      {note !== undefined && <p className="turn-note">{note}</p>}
      {!isSaved(turn) && <p className="turn-note">Tin nhắn này chưa được lưu vào lịch sử.</p>}
    </>
  );
}

export function TurnView({ turn, onOpenCitation }: Props) {
  const { run } = turn;
  const text = answerText(run);
  const cited = citations(run);
  return (
    <article className="turn">
      <p className="bubble bubble-user">{turn.question}</p>
      <div
        className="bubble bubble-assistant"
        aria-live="polite"
        aria-busy={run.status === "running"}
      >
        <Timeline run={run} />
        {text !== "" && (
          <AnswerText text={text} citations={cited} onOpenCitation={onOpenCitation} />
        )}
        <CitationList citations={cited} onOpenCitation={onOpenCitation} />
        <Problem turn={turn} />
      </div>
    </article>
  );
}
