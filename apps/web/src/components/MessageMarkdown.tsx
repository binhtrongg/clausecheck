import { Children, createContext, useContext, useMemo, type ComponentProps } from "react";
import { Streamdown, defaultRehypePlugins, type Components, type ExtraProps } from "streamdown";
import type { Citation } from "../api/types";
import { CitedText, type OpenCitation } from "./Citation";

const safePlugins = [defaultRehypePlugins.sanitize, defaultRehypePlugins.harden];
const isSafeUrl = (url: string) => /^(https?:|mailto:)/i.test(url);

interface Props {
  text: string;
  streaming?: boolean;
  citations: readonly Citation[];
  onOpenCitation: OpenCitation;
}

type CitationSource = Pick<Props, "citations" | "onOpenCitation">;

const CitationContext = createContext<CitationSource>({
  citations: [],
  onOpenCitation: () => undefined,
});

function CitedParagraph({ children }: ComponentProps<"p"> & ExtraProps) {
  const { citations, onOpenCitation } = useContext(CitationContext);
  return (
    <p>
      {Children.map(children, (child) =>
        typeof child === "string" ? (
          <CitedText text={child} citations={citations} onOpenCitation={onOpenCitation} />
        ) : (
          child
        ),
      )}
    </p>
  );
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
  p: CitedParagraph,
};

/** Presentation only; never allow answer HTML or remote images into the document. */
export function MessageMarkdown({ text, streaming = false, citations, onOpenCitation }: Props) {
  const source = useMemo(() => ({ citations, onOpenCitation }), [citations, onOpenCitation]);

  return (
    <CitationContext value={source}>
      <Streamdown
        skipHtml
        rehypePlugins={safePlugins}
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
