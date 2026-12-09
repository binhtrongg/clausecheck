import type { Citation } from "../api/types";
import { citationsWithoutMarker } from "../chat/citationMarkers";
import { answerText, citations, outcome } from "../chat/selectors";
import { isSaved, turnRunId, type Turn } from "../chat/turns";
import { AnswerText } from "./AnswerText";
import { CitationList } from "./CitationList";
import { FeedbackBar } from "./FeedbackBar";
import { Mascot } from "./Mascot";
import { Timeline } from "./Timeline";
import { TurnProblem } from "./TurnProblem";
import { Message, MessageContent } from "./ai-elements/message";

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
  const waiting = run.status === "running" && text === "" && run.rootIds.length === 0;
  return (
    <article className="flex flex-col gap-7">
      {turn.question !== "" && (
        <Message from="user">
          <MessageContent>{turn.question}</MessageContent>
        </Message>
      )}
      {/* One short announcement per turn instead of a live region over the streaming text. */}
      {waiting ? (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Mascot size={44} state="thinking" decorative />
          Đang trả lời…
        </p>
      ) : (
        <p className="sr-only" role="status">
          {run.status === "running" ? "Đang trả lời…" : ""}
          {run.status === "complete" ? "Đã trả lời xong." : ""}
        </p>
      )}
      <Message from="assistant">
        <MessageContent aria-busy={run.status === "running"}>
          <Timeline run={run} hasAnswer={text !== ""} />
          {text !== "" && (
            <AnswerText
              text={text}
              citations={cited}
              onOpenCitation={onOpenCitation}
              streaming={run.status === "running"}
            />
          )}
          <CitationList
            citations={citationsWithoutMarker(text, cited)}
            onOpenCitation={onOpenCitation}
          />
          <TurnProblem turn={turn} isLast={isLast} canRetry={canRetry} onRetry={onRetry} />
          {runId !== null && canRate(turn) && (
            <FeedbackBar key={runId} runId={runId} initialFeedback={stored?.feedback} />
          )}
        </MessageContent>
      </Message>
    </article>
  );
}
