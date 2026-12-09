import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type MascotState = "idle" | "thinking" | "searching" | "done" | "refuse" | "error";

// Illustration palette: deliberately independent of the UI theme tokens.
const INK = "#12141f";
const SUIT = "#1F2A44";
const TIE = "#2B59D9";
const GOLD = "#E8B923";
const SKIN = "#F6C09A";
const SKIN_SHADE = "#F0B48C";
const HAIR = "#E5322D";
const HAIR_SHINE = "#FF7A6B";
const FRAME = "#6B6F80";
const BLUSH = "#F4A79D";
const TONGUE = "#F08A8A";

interface Face {
  eyes: ReactNode;
  brows: ReactNode;
  mouth: ReactNode;
  /** Drawn inside the head group, over the face. */
  overlay?: ReactNode;
  /** Drawn behind the hair. */
  behindHair?: ReactNode;
  /** Drawn beside the head, outside the bobbing group. */
  aside?: ReactNode;
}

const stroke = (width: number) => ({ fill: "none", strokeWidth: width });

function Pupils({ y, x = [101, 141], className }: { y: number; x?: number[]; className: string }) {
  return (
    <g className={className} stroke="none">
      {x.map((cx) => (
        <ellipse key={cx} cx={cx} cy={y} rx="5" ry="6.5" fill={INK} />
      ))}
    </g>
  );
}

const SPIRAL = "M101 110a3 3 0 0 1 6 0a6 6 0 0 1-12 0a9 9 0 0 1 18 0";

const FACES: Record<MascotState, Face> = {
  idle: {
    eyes: <Pupils y={110} className="animate-mascot-blink" />,
    brows: <path d="M82 94 114 99M128 92q14-9 28-1" {...stroke(5)} />,
    mouth: <path d="M102 144q20 10 40-8M142 136l4-4" {...stroke(4)} />,
  },
  thinking: {
    eyes: <Pupils y={104} x={[105, 145]} className="animate-mascot-blink" />,
    brows: <path d="M82 92q16-8 32-2M128 88q14-9 28-1" {...stroke(5)} />,
    mouth: <path d="M108 146q8-4 14 0t14 0" {...stroke(4)} />,
    aside: (
      <g strokeWidth="3">
        <rect x="178" y="22" width="52" height="28" rx="14" fill="#fff" />
        <circle className="animate-mascot-pulse" cx="193" cy="36" r="4" fill={INK} stroke="none" />
        <circle className="animate-mascot-pulse [animation-delay:.2s]" cx="204" cy="36" r="4" fill={INK} stroke="none" />
        <circle className="animate-mascot-pulse [animation-delay:.4s]" cx="215" cy="36" r="4" fill={INK} stroke="none" />
        <circle cx="174" cy="58" r="4" fill="#fff" />
        <circle cx="168" cy="68" r="2.5" fill="#fff" />
      </g>
    ),
  },
  searching: {
    eyes: <Pupils y={110} className="animate-mascot-scan" />,
    brows: <path d="M84 96 114 98M128 98 158 96" {...stroke(5)} />,
    mouth: (
      <>
        <path d="M112 146q10 6 20 0" {...stroke(4)} />
        <path d="M122 150q5 10 11 2" fill={TONGUE} strokeWidth="2.5" />
      </>
    ),
    overlay: (
      <>
        <circle cx="148" cy="116" r="23" fill="#fff" fillOpacity=".3" stroke={INK} strokeWidth="5" />
        <path d="M165 133 186 154" strokeWidth="9" />
      </>
    ),
  },
  done: {
    eyes: <path d="M88 114q13-15 26 0M128 114q13-15 26 0" {...stroke(5)} />,
    brows: <path d="M82 90q16-9 32-3M128 87q14-9 28-1" {...stroke(5)} />,
    mouth: (
      <>
        <path d="M100 136q22 26 44 0z" fill="#8A2A33" strokeWidth="3.5" />
        <path d="M112 148q10-8 20 0" fill={TONGUE} stroke="none" />
      </>
    ),
    aside: (
      <>
        <path d="M200 70l5 13 13 5-13 5-5 13-5-13-13-5 13-5z" fill={GOLD} strokeWidth="3" />
        <path d="M30 92l3 8 8 3-8 3-3 8-3-8-8-3 8-3z" fill={GOLD} strokeWidth="2.5" />
      </>
    ),
  },
  refuse: {
    eyes: <Pupils y={113} x={[99, 139]} className="animate-mascot-blink" />,
    brows: <path d="M82 102 114 92M128 92 158 102" {...stroke(5)} />,
    mouth: <path d="M108 148h32" {...stroke(4)} />,
    aside: (
      <path
        className="animate-mascot-drop"
        d="M178 82q9 13 0 18q-9-5 0-18z"
        fill="#8EC5FF"
        strokeWidth="3"
      />
    ),
  },
  error: {
    behindHair: <path d="M70 72 46 58 72 64Z M170 70 196 52 172 78Z" fill={HAIR} />,
    eyes: (
      <>
        <path className="animate-mascot-spin" d={SPIRAL} {...stroke(2.6)} />
        <path className="animate-mascot-spin" d={SPIRAL.replace("M101", "M141")} {...stroke(2.6)} />
      </>
    ),
    brows: <path d="M82 98 114 94M128 94 158 98" {...stroke(5)} />,
    mouth: <path d="M104 148q8-8 16 0t16 0" {...stroke(4)} />,
    overlay: (
      <g transform="rotate(-24 154 130)">
        <rect x="144" y="126" width="22" height="9" rx="2" fill="#F5E1B8" strokeWidth="2.5" />
      </g>
    ),
  },
};

function Body() {
  return (
    <>
      <path d="M16 260C20 214 58 198 92 192H148C182 198 220 214 224 260Z" fill={SUIT} />
      <path d="M92 192 120 240 148 192" fill="#fff" />
      <path d="M112 214h16l5 46h-26z" fill={TIE} />
      <path d="M92 192 104 232M148 192 136 232" fill="none" />
      <path d="M168 232l6-3 6 3m-12 0 6 3 6-3M174 229v8" fill="none" stroke={GOLD} strokeWidth="2.5" />
    </>
  );
}

function Head({ face }: { face: Face }) {
  return (
    <g className="animate-mascot-bob">
      <rect x="104" y="160" width="32" height="36" fill={SKIN_SHADE} />
      <ellipse cx="72" cy="120" rx="9" ry="12" fill={SKIN_SHADE} />
      <ellipse cx="168" cy="120" rx="9" ry="12" fill={SKIN_SHADE} />
      <ellipse cx="120" cy="114" rx="48" ry="56" fill={SKIN} />
      {face.behindHair}
      <path
        d="M68 106C54 82 64 54 84 46L78 24 100 38 108 14 122 36 140 16 146 40 168 28 164 54C186 68 186 94 172 108 170 88 160 76 148 70 132 82 104 80 92 70 80 78 72 92 68 106Z"
        fill={HAIR}
      />
      <path d="M96 52q12-6 22 0M132 50q10-4 20 2" fill="none" stroke={HAIR_SHINE} strokeWidth="3" />
      {face.eyes}
      {face.brows}
      <circle cx="101" cy="110" r="16" fill="#fff" fillOpacity=".28" stroke={FRAME} strokeWidth="3" />
      <circle cx="141" cy="110" r="16" fill="#fff" fillOpacity=".28" stroke={FRAME} strokeWidth="3" />
      <path d="M117 108h8M85 106l-13-3M157 106l12-3" fill="none" stroke={FRAME} strokeWidth="3" />
      <path d="M121 120q-5 12 2 14" fill="none" strokeWidth="3" />
      {face.mouth}
      {face.overlay}
      <circle cx="86" cy="138" r="6" fill={BLUSH} opacity=".6" stroke="none" />
      <circle cx="156" cy="136" r="6" fill={BLUSH} opacity=".6" stroke="none" />
    </g>
  );
}

interface Props {
  state?: MascotState;
  /** Rendered height and width in px. */
  size?: number;
  label?: string;
  /** Hide from assistive technology when text next to it already says the same. */
  decorative?: boolean;
  className?: string;
}

/** Đam, the assistant's face. The state only changes expression and motion. */
export function Mascot({ state = "idle", size = 32, label = "Đam", decorative = false, className }: Props) {
  const face = FACES[state];
  return (
    <svg
      className={cn(
        "shrink-0 overflow-visible [&_*]:origin-center [&_*]:[transform-box:fill-box]",
        "motion-reduce:[&_*]:animate-none",
        className,
      )}
      width={size}
      height={size}
      viewBox="0 0 240 260"
      role={decorative ? undefined : "img"}
      aria-label={decorative ? undefined : label}
      aria-hidden={decorative || undefined}
    >
      <g stroke={INK} strokeWidth="4" strokeLinejoin="round" strokeLinecap="round">
        <Body />
        <Head face={face} />
        {face.aside}
      </g>
    </svg>
  );
}
