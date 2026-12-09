import { useState } from "react";
import { CheckIcon, CircleAlertIcon } from "lucide-react";
import type { BlockNode, RunState, StepStatus } from "../chat/runState";
import { citedArticleCount, currentStep, hasRunningStep, stepIds } from "../chat/steps";
import {
  ChainOfThought,
  ChainOfThoughtContent,
  ChainOfThoughtHeader,
  ChainOfThoughtStep,
} from "./ai-elements/chain-of-thought";
import { Spinner } from "@/components/ui/spinner";

const ANNOUNCE: Record<StepStatus, string> = {
  running: "Đang chạy",
  done: "Đã xong",
  error: "Lỗi",
};
const TONE: Record<StepStatus, "active" | "complete" | "error"> = {
  running: "active",
  done: "complete",
  error: "error",
};

function StatusIcon({ status }: { status: StepStatus }) {
  if (status === "running") return <Spinner />;
  if (status === "error") return <CircleAlertIcon className="size-4" aria-hidden="true" />;
  return <CheckIcon className="size-4" aria-hidden="true" />;
}

function Steps({ run, ids }: { run: RunState; ids: readonly string[] }) {
  return ids.map((id) => {
    const block = run.blocks[id];
    return (
      <ChainOfThoughtStep
        key={id}
        status={TONE[block.stepStatus]}
        icon={<StatusIcon status={block.stepStatus} />}
        label={block.label}
        announce={ANNOUNCE[block.stepStatus]}
        description={block.detail}
      >
        <Steps run={run} ids={block.childIds} />
      </ChainOfThoughtStep>
    );
  });
}

/** What the closed block says: the step in progress, or what the finished run looked up. */
function Summary({ run, step, count }: { run: RunState; step: BlockNode; count: number }) {
  if (step.stepStatus === "running") {
    return (
      <>
        <Spinner />
        <span className="truncate" title={step.label}>
          {step.label}
        </span>
      </>
    );
  }
  const articles = citedArticleCount(run);
  return <span>{articles > 0 ? `Đã tra cứu ${articles} điều luật` : `Đã thực hiện ${count} bước`}</span>;
}

/**
 * Steps, tool calls and subagents of one run. Closed it is one line: the step in progress, or
 * a summary once done; opened it lists every step with its detail.
 */
export function Timeline({ run }: { run: RunState }) {
  const [open, setOpen] = useState(false);
  const ids = stepIds(run);
  const step = currentStep(run);
  if (step === null) return null;
  const running = hasRunningStep(run);
  return (
    <ChainOfThought open={open} onOpenChange={setOpen}>
      <ChainOfThoughtHeader className="max-w-full">
        {open ? (
          <span>{running ? "Đang thực hiện…" : `Các bước đã thực hiện (${ids.length})`}</span>
        ) : (
          <Summary run={run} step={step} count={ids.length} />
        )}
      </ChainOfThoughtHeader>
      <ChainOfThoughtContent>
        <Steps run={run} ids={ids} />
      </ChainOfThoughtContent>
    </ChainOfThought>
  );
}
