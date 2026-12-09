import type { Citation } from "../api/types";
import { lazy, Suspense } from "react";
import { splitCitationMarkers } from "../chat/citationMarkers";

export const preloadMarkdown = () => import("./MessageMarkdown");
const Markdown = lazy(() => preloadMarkdown().then((module) => ({ default: module.MessageMarkdown })));

interface Props {
  text: string;
  citations: readonly Citation[];
  onOpenCitation: (citation: Citation) => void;
  streaming?: boolean;
}

export function AnswerText({ text, citations, onOpenCitation, streaming = false }: Props) {
  return (
    <div className="answer-text"><Suspense fallback={<p>{splitCitationMarkers(text, citations).map((segment, index) => segment.kind === "text" ? segment.text : <button key={index} type="button" className="citation-inline" onClick={() => onOpenCitation(segment.citation)}>{segment.text}</button>)}</p>}><Markdown text={text} citations={citations} onOpenCitation={onOpenCitation} streaming={streaming} /></Suspense></div>
  );
}
