import { useMemo } from "react";
import { Streamdown, defaultRehypePlugins, type Components } from "streamdown";
import type { Citation } from "../api/types";
import { splitCitationMarkers } from "../chat/citationMarkers";

const safePlugins = [defaultRehypePlugins.sanitize, defaultRehypePlugins.harden];

/** Presentation only; never allow answer HTML or remote images into the document. */
export function MessageMarkdown({ text, streaming = false, citations, onOpenCitation }: { text: string; streaming?: boolean; citations: readonly Citation[]; onOpenCitation: (citation: Citation) => void }) {
  const components = useMemo<Components>(() => {
    function renderText(child: React.ReactNode): React.ReactNode {
      if (typeof child !== "string") return child;
      return splitCitationMarkers(child, citations).map((segment, index) => segment.kind === "text" ? segment.text : <button key={index} type="button" className="citation-inline" onClick={() => onOpenCitation(segment.citation)}>{segment.text}</button>);
    }
    return {
    a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>,
    p: ({ children }) => <p>{Array.isArray(children) ? children.map(renderText) : renderText(children)}</p>,
    };
  }, [citations, onOpenCitation]);
  return <Streamdown skipHtml rehypePlugins={safePlugins} disallowedElements={["img"]} components={components} isAnimating={streaming} animated={false} urlTransform={(url) => /^(https?:|mailto:)/i.test(url) ? url : ""}>{text}</Streamdown>;
}
