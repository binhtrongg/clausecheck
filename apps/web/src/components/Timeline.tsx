import type { RunState, BlockNode } from "../chat/runState";
import { Trace, TraceIcon, TraceLine, TraceTitle } from "./ui/trace";

const STEP_TYPES: ReadonlySet<string> = new Set(["step", "tool_call", "subagent"]);

function label(block: BlockNode): string {
  const { spec } = block;
  return spec.type === "step" || spec.type === "tool_call" || spec.type === "subagent"
    ? spec.label
    : "";
}

function TimelineItem({ run, block }: { run: RunState; block: BlockNode }) {
  const children = block.childIds.map((id) => run.blocks[id]);
  return (
    <li className="timeline-item" data-open={block.open}>
      <TraceLine status={block.open ? "running" : undefined}>
        <TraceIcon>{block.open ? "●" : "✓"}</TraceIcon>
        <TraceTitle><span className="timeline-state">{block.open ? "Đang chạy" : "Đã xong"}</span>{" · "}<span className="timeline-label">{label(block)}</span></TraceTitle>
      </TraceLine>
      {block.status !== null && <span className="timeline-status">{block.status}</span>}
      {children.length > 0 && (
        <ul className="timeline-children">
          {children.map((child) => (
            <TimelineItem key={child.id} run={run} block={child} />
          ))}
        </ul>
      )}
    </li>
  );
}

/** Steps, tool calls and subagents of one run; collapsed once the run has finished. */
export function Timeline({ run, hasAnswer = false }: { run: RunState; hasAnswer?: boolean }) {
  const steps = run.rootIds.map((id) => run.blocks[id]).filter((b) => STEP_TYPES.has(b.spec.type));
  if (steps.length === 0) return null;
  const running = run.status === "running";
  return (
    <details className="timeline" open={running && !hasAnswer}>
      <summary>
        {running ? "Đang xử lý…" : "Các bước đã thực hiện"} ({steps.length})
      </summary>
      <Trace><ul>
        {steps.map((block) => (
          <TimelineItem key={block.id} run={run} block={block} />
        ))}
      </ul></Trace>
    </details>
  );
}
