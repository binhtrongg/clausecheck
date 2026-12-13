import { useMemo } from "react";
import { articlesWithoutMarker, sourcesOf } from "../chat/citationSources";
import { stepIds } from "../chat/steps";
import { answerText, outcome } from "../chat/selectors";
import { isSaved, turnRunId, type Turn } from "../chat/turns";
import { useBriefFlag } from "../hooks/useBriefFlag";
import { AnswerText } from "./AnswerText";
import { type OpenCitation } from "./Citation";
import { CitationList } from "./CitationList";
import { CitationScope, type CitationScopeValue } from "./citationScope";
import { FeedbackBar } from "./FeedbackBar";
import { Mascot } from "./Mascot";
import { Timeline } from "./Timeline";
import { TurnProblem } from "./TurnProblem";
import { moodOf } from "./turnMood";
import { MessageAttachments } from "./MessageAttachments";
import { Message, MessageContent } from "./ai-elements/message";

interface Props {
  turn: Turn;
  isLast: boolean;
  canRetry: boolean;
  onRetry: () => void;
  onOpenCitation: OpenCitation;
  registerChip: CitationScopeValue["registerChip"];
}

/** Only answers the server stored can be rated, and only once they have ended. */
function canRate(turn: Turn): boolean {
  if (!isSaved(turn) || turnRunId(turn) === null) return false;
  if (turn.stored !== null) return turn.stored.content !== "";
  const result = outcome(turn.run);
  return result === "complete" || result === "partial";
}

const AVATAR_SIZE = 48;
/** How long Đam keeps the happy face after an answer finishes. */
const DONE_FACE_MS = 4000;

export function TurnView({ turn, isLast, canRetry, onRetry, onOpenCitation, registerChip }: Props) {
  const { run, stored } = turn;
  const text = stored?.content ?? answerText(run);
  const sources = sourcesOf(turn);
  const runId = turnRunId(turn);
  const scope = useMemo(() => ({ turnId: turn.id, registerChip }), [turn.id, registerChip]);
  const waiting = run.status === "running" && text === "" && run.rootIds.length === 0;
  // A reply with no step needed no search (small talk): nothing to be pleased about.
  const answered = run.status === "complete" && stepIds(run).length > 0;
  const celebrating = useBriefFlag(stored === null && answered, DONE_FACE_MS);
  const mood = moodOf({ turn, hasText: text !== "", waiting, celebrating });
  return (
    <CitationScope value={scope}>
    <article className="flex flex-col gap-7">
      {(turn.question !== "" || turn.attachments.length > 0) && (
        <Message from="user">
          <MessageContent>
            <MessageAttachments attachments={turn.attachments} />
            {turn.question}
          </MessageContent>
        </Message>
      )}
      <Message from="assistant" className="relative flex-row items-start gap-3">
        {/* Hangs in the left margin once the chat is wide enough for the 720 px column plus
            the avatar (860 px); narrower (phones, article panel open) it sits beside the text. */}
        <div className="shrink-0 @min-[860px]:absolute @min-[860px]:top-0 @min-[860px]:-left-16">
          <Mascot size={AVATAR_SIZE} state={mood} decorative />
        </div>
        <MessageContent className="flex-1 pt-1.5" aria-busy={run.status === "running"}>
          {/* One short announcement per turn instead of a live region over the streaming text. */}
          {waiting ? (
            <p role="status" className="text-sm text-muted-foreground">
              Đang trả lời…
            </p>
          ) : (
            <p className="sr-only" role="status">
              {run.status === "running" ? "Đang trả lời…" : ""}
              {run.status === "complete" ? "Đã trả lời xong." : ""}
            </p>
          )}
          <Timeline run={run} />
          {text !== "" && (
            <AnswerText
              text={text}
              sources={sources}
              onOpenCitation={onOpenCitation}
            />
          )}
          <CitationList
            articles={articlesWithoutMarker(text, sources.citations)}
            onOpenCitation={onOpenCitation}
          />
          <TurnProblem turn={turn} isLast={isLast} canRetry={canRetry} onRetry={onRetry} />
          {runId !== null && canRate(turn) && (
            <FeedbackBar key={runId} runId={runId} initialFeedback={stored?.feedback} />
          )}
        </MessageContent>
      </Message>
    </article>
    </CitationScope>
  );
}
