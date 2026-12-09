import { Streamdown, type Components } from "streamdown";

const components: Components = {
  a: ({ href, children }) => <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>,
};

/** Presentation only; never allow answer HTML or remote images into the document. */
export function MessageMarkdown({ text, streaming = false }: { text: string; streaming?: boolean }) {
  return <Streamdown skipHtml disallowedElements={["img"]} components={components} isAnimating={streaming} urlTransform={(url) => /^(https?:|mailto:)/i.test(url) ? url : ""}>{text}</Streamdown>;
}
