import { Children, useMemo, type ReactNode } from "react";
import { Streamdown, defaultRehypePlugins, type Components } from "streamdown";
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

/** Presentation only; never allow answer HTML or remote images into the document. */
export function MessageMarkdown({ text, streaming = false, citations, onOpenCitation }: Props) {
  const components = useMemo<Components>(() => {
    const withChips = (child: ReactNode): ReactNode =>
      typeof child === "string" ? (
        <CitedText text={child} citations={citations} onOpenCitation={onOpenCitation} />
      ) : (
        child
      );
    return {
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
      p: ({ children }) => <p>{Children.map(children, withChips)}</p>,
    };
  }, [citations, onOpenCitation]);

  return (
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
  );
}
