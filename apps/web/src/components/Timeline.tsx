import { useState } from "react";
import { CheckIcon, LoaderCircleIcon } from "lucide-react";
import type { BlockNode, RunState } from "../chat/runState";
import {
  ChainOfThought,
  ChainOfThoughtContent,
  ChainOfThoughtHeader,
  ChainOfThoughtStep,
} from "./ai-elements/chain-of-thought";
import { Mascot } from "./Mascot";

const STEP_TYPES: ReadonlySet<string> = new Set(["step", "tool_call", "subagent"]);

function label(block: BlockNode): string {
  const { spec } = block;
  return spec.type === "step" || spec.type === "tool_call" || spec.type === "subagent"
    ? spec.label
    : "";
}

function Steps({ run, ids }: { run: RunState; ids: readonly string[] }) {
  return ids.map((id) => {
    const block = run.blocks[id];
    return (
      <ChainOfThoughtStep
        key={id}
        status={block.open ? "active" : "complete"}
        icon={block.open ? LoaderCircleIcon : CheckIcon}
        label={
          <>
            <span className="sr-only">{block.open ? "Đang chạy" : "Đã xong"}: </span>
            <span>{label(block)}</span>
          </>
        }
        description={block.status}
      >
        <Steps run={run} ids={block.childIds} />
      </ChainOfThoughtStep>
    );
  });
}

/** Steps, tool calls and subagents of one run; collapsed once the answer starts. */
export function Timeline({ run, hasAnswer = false }: { run: RunState; hasAnswer?: boolean }) {
  // The reader's own toggle wins over the automatic open/closed state.
  const [chosen, setChosen] = useState<boolean | null>(null);
  const stepIds = run.rootIds.filter((id) => STEP_TYPES.has(run.blocks[id].spec.type));
  if (stepIds.length === 0) return null;
  const running = run.status === "running";
  return (
    <ChainOfThought open={chosen ?? (running && !hasAnswer)} onOpenChange={setChosen}>
      <ChainOfThoughtHeader
        icon={<Mascot size={28} state={running ? "searching" : "done"} decorative />}
      >
        {running ? "Đang xử lý…" : "Các bước đã thực hiện"} ({stepIds.length})
      </ChainOfThoughtHeader>
      <ChainOfThoughtContent>
        <Steps run={run} ids={stepIds} />
      </ChainOfThoughtContent>
    </ChainOfThought>
  );
}
