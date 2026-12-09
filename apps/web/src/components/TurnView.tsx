import type { Citation } from "../api/types";
import { answerText, citations, outcome } from "../chat/selectors";
import { isSaved, turnRunId, type Turn } from "../chat/turns";
import { AnswerText } from "./AnswerText";
import { CitationList } from "./CitationList";
import { FeedbackBar } from "./FeedbackBar";
import { Timeline } from "./Timeline";
import { TurnProblem } from "./TurnProblem";
import { Message, MessageContent } from "./ui/message";

interface Props {
  turn: Turn;
  isLast: boolean;
  canRetry: boolean;
  onRetry: () => void;
  onOpenCitation: (citation: Citation) => void;
}

/** Only answers the server stored can be rated, and only once they have ended. */
function canRate(turn: Turn): boolean {
  if (!isSaved(turn) || turnRunId(turn) === null) return false;
  if (turn.stored !== null) return turn.stored.content !== "";
  const result = outcome(turn.run);
  return result === "complete" || result === "partial";
}

export function TurnView({ turn, isLast, canRetry, onRetry, onOpenCitation }: Props) {
  const { run, stored } = turn;
  const text = stored?.content ?? answerText(run);
  const cited = stored?.citations ?? citations(run);
  const runId = turnRunId(turn);
  return (
    <article className="turn">
      {turn.question !== "" && <p className="bubble bubble-user">{turn.question}</p>}
      {/* One short announcement per turn instead of a live region over the streaming text. */}
      <p className="visually-hidden" role="status">
        {run.status === "running" ? "Đang trả lời…" : ""}
        {run.status === "complete" ? "Đã trả lời xong." : ""}
      </p>
      <Message><MessageContent className="bubble bubble-assistant" aria-busy={run.status === "running"}>
        <Timeline run={run} hasAnswer={text !== ""} />
        {text !== "" && (
          <AnswerText text={text} citations={cited} onOpenCitation={onOpenCitation} streaming={run.status === "running"} />
        )}
        <CitationList citations={cited} onOpenCitation={onOpenCitation} />
        <TurnProblem turn={turn} isLast={isLast} canRetry={canRetry} onRetry={onRetry} />
        {runId !== null && canRate(turn) && <FeedbackBar key={runId} runId={runId} initialFeedback={stored?.feedback} />}
      </MessageContent></Message>
    </article>
  );
}
