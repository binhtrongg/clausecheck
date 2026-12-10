import { lazy, Suspense } from "react";
import { trimOpenMarker } from "../chat/citationMarkers";
import type { CitationSources } from "../chat/citationSources";
import { CitedText, type OpenCitation } from "./Citation";

export const preloadMarkdown = () => import("./MessageMarkdown");
const Markdown = lazy(() =>
  preloadMarkdown().then((module) => ({ default: module.MessageMarkdown })),
);

interface Props {
  text: string;
  sources: CitationSources;
  onOpenCitation: OpenCitation;
}

export function AnswerText({ text, sources, onOpenCitation }: Props) {
  const streaming = sources.phase === "streaming";
  const shown = streaming ? trimOpenMarker(text) : text;
  const plain = <CitedText text={shown} sources={sources} onOpenCitation={onOpenCitation} />;
  return (
    <div data-slot="answer-text" className="text-base leading-[1.7] [&_li]:my-1 [&_ol]:list-decimal [&_ol]:pl-6 [&_p+p]:mt-3 [&_ul]:list-disc [&_ul]:pl-6">
      <Suspense fallback={<p className="whitespace-pre-wrap">{plain}</p>}>
        <Markdown
          text={shown}
          sources={sources}
          onOpenCitation={onOpenCitation}
          streaming={streaming}
        />
      </Suspense>
    </div>
  );
}
