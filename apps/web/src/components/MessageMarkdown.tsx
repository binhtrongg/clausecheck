import { createContext, useContext, useMemo } from "react";
import { Streamdown, defaultRehypePlugins, type Components, type ExtraProps } from "streamdown";
import type { CitationSources } from "../chat/citationSources";
import { CitedText, type OpenCitation } from "./Citation";
import { MARKER_TAG, rehypeCitations } from "./rehypeCitations";

// Citations go last: their element is ours and would not survive the sanitizer.
const plugins = [defaultRehypePlugins.sanitize, defaultRehypePlugins.harden, rehypeCitations];
const isSafeUrl = (url: string) => /^(https?:|mailto:)/i.test(url);

interface Props {
  text: string;
  streaming?: boolean;
  sources: CitationSources;
  onOpenCitation: OpenCitation;
}

type CitationSource = Pick<Props, "sources" | "onOpenCitation">;

const CitationContext = createContext<CitationSource>({
  sources: { citations: [], unverified: new Set(), phase: "stopped" },
  onOpenCitation: () => undefined,
});

// The element holds exactly one text child: the marker as written.
function MarkdownMarker({ children }: Record<string, unknown> & ExtraProps) {
  const { sources, onOpenCitation } = useContext(CitationContext);
  return <CitedText text={String(children)} sources={sources} onOpenCitation={onOpenCitation} />;
}

// Must stay one constant object: React remounts everything under a component whose identity
// changes, which would replace the citation chips and drop the focus returned to one of them.
const components: Components = {
  a: ({ href, children }) => (
    <a
      className="text-primary underline underline-offset-2"
      href={href}
      target="_blank"
      rel="noopener noreferrer"
    >
      {children}
    </a>
  ),
  [MARKER_TAG]: MarkdownMarker,
};

/** Presentation only; never allow answer HTML or remote images into the document. */
export function MessageMarkdown({ text, streaming = false, sources, onOpenCitation }: Props) {
  const source = useMemo(() => ({ sources, onOpenCitation }), [sources, onOpenCitation]);

  return (
    <CitationContext value={source}>
      <Streamdown
        skipHtml
        rehypePlugins={plugins}
        disallowedElements={["img"]}
        components={components}
        isAnimating={streaming}
        animated={false}
        urlTransform={(url) => (isSafeUrl(url) ? url : "")}
      >
        {text}
      </Streamdown>
    </CitationContext>
  );
}
