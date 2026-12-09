import { lazy, Suspense } from "react";
import type { Citation } from "../api/types";
import { CitedText, type OpenCitation } from "./Citation";

export const preloadMarkdown = () => import("./MessageMarkdown");
const Markdown = lazy(() =>
  preloadMarkdown().then((module) => ({ default: module.MessageMarkdown })),
);

interface Props {
  text: string;
  citations: readonly Citation[];
  onOpenCitation: OpenCitation;
  streaming?: boolean;
}

export function AnswerText({ text, citations, onOpenCitation, streaming = false }: Props) {
  const plain = <CitedText text={text} citations={citations} onOpenCitation={onOpenCitation} />;
  return (
    <div data-slot="answer-text" className="text-base leading-[1.7] [&_li]:my-1 [&_ol]:list-decimal [&_ol]:pl-6 [&_p+p]:mt-3 [&_ul]:list-disc [&_ul]:pl-6">
      <Suspense fallback={<p className="whitespace-pre-wrap">{plain}</p>}>
        <Markdown
          text={text}
          citations={citations}
          onOpenCitation={onOpenCitation}
          streaming={streaming}
        />
      </Suspense>
    </div>
  );
}
