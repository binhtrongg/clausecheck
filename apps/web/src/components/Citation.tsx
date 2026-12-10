import { useContext } from "react";
import { TriangleAlertIcon } from "lucide-react";
import type { Citation } from "../api/types";
import { splitCitationMarkers, type MarkerRef } from "../chat/citationMarkers";
import { refLabel, resolveRef, type CitationSources, type RefState } from "../chat/citationSources";
import { CitationScope } from "./citationScope";
import { Button } from "@/components/ui/button";

export function citationLabel(citation: Citation): string {
  const clause = citation.clause_no ? ` · khoản ${citation.clause_no}` : "";
  return `Điều ${citation.article_no}${clause}`;
}

export interface ChipOrigin {
  /** The chip that was used. */
  element: HTMLElement;
  /** Finds a stand-in when that element has been replaced, e.g. once Markdown has loaded. */
  key: string;
}

export type OpenCitation = (citation: Citation, origin?: ChipOrigin) => void;

const CHIP_SHAPE = "mx-0.5 h-6 rounded-full px-2 text-[13px] font-medium";
const UNVERIFIED_HINT = "Điều này chưa được tra cứu";

interface ChipProps {
  citation: Citation;
  onOpen: OpenCitation;
  label?: string;
}

/** A tappable reference to one article; opens its original wording. */
export function CitationChip({ citation, onOpen, label = citationLabel(citation) }: ChipProps) {
  const { turnId, registerChip } = useContext(CitationScope);
  const key = `${turnId}/${label}`;
  return (
    <Button
      ref={(element) => registerChip(key, element)}
      type="button"
      variant="ghost"
      className={`${CHIP_SHAPE} bg-primary/10 text-primary hover:bg-primary/15 hover:text-primary`}
      onClick={(event) => onOpen(citation, { element: event.currentTarget, key })}
    >
      {label}
    </Button>
  );
}

function Reference({
  state,
  label,
  onOpen,
}: {
  state: RefState;
  label: string;
  onOpen: OpenCitation;
}) {
  switch (state.kind) {
    case "verified":
      return <CitationChip citation={state.citation} label={label} onOpen={onOpen} />;
    case "pending":
      // The same shape as a chip, so nothing jumps when the citation block arrives.
      return (
        <span
          data-citation="pending"
          className={`${CHIP_SHAPE} inline-flex items-center bg-muted text-muted-foreground`}
        >
          {label}
        </span>
      );
    case "unverified":
      return (
        <span data-citation="unverified" title={UNVERIFIED_HINT} className="mx-0.5">
          {label}
          <TriangleAlertIcon aria-hidden className="ml-0.5 inline size-3.5 text-amber-600" />
          <span className="sr-only"> ({UNVERIFIED_HINT.toLowerCase()})</span>
        </span>
      );
    case "unchecked":
      return <span data-citation="unchecked">{label}</span>;
  }
}

interface MarkerProps {
  refs: readonly MarkerRef[];
  sources: CitationSources;
  onOpenCitation: OpenCitation;
}

function CitationMarker({ refs, sources, onOpenCitation }: MarkerProps) {
  return refs.map((ref, index) => (
    <Reference
      key={`${index}/${refLabel(ref)}`}
      state={resolveRef(ref, refs.length === 1, sources)}
      label={refLabel(ref)}
      onOpen={onOpenCitation}
    />
  ));
}

interface TextProps {
  text: string;
  sources: CitationSources;
  onOpenCitation: OpenCitation;
}

/** Plain text in which every "[Điều …]" marker is shown as a citation. */
export function CitedText({ text, sources, onOpenCitation }: TextProps) {
  return splitCitationMarkers(text).map((segment, index) =>
    segment.kind === "text" ? (
      segment.text
    ) : (
      <CitationMarker
        key={index}
        refs={segment.refs}
        sources={sources}
        onOpenCitation={onOpenCitation}
      />
    ),
  );
}
