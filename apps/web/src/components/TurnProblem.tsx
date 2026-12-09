import type { ReactNode } from "react";
import { ApiError } from "../api/errors";
import { describeQuotaReset } from "../chat/quotaReset";
import { describeHttpFailure } from "../chat/failureMessages";
import { outcome } from "../chat/selectors";
import { isSaved, type Turn } from "../chat/turns";
import { LoginLink } from "./LoginLink";
import { Mascot, type MascotState } from "./Mascot";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const OUTCOME_NOTE: Record<string, string> = {
  partial: "Câu trả lời bị gián đoạn giữa chừng.",
  cancelled: "Bạn đã dừng câu trả lời này.",
  interrupted: "Mất kết nối. Mở lại hội thoại để xem phần đã lưu.",
};

const STORED_NOTE: Record<string, string> = {
  partial: "Câu trả lời bị gián đoạn giữa chừng.",
  cancelled: "Câu trả lời đã bị dừng.",
  error: "Câu hỏi này chưa nhận được câu trả lời do lỗi hệ thống.",
};

const Note = ({ children }: { children: ReactNode }) => (
  <p className="text-sm text-muted-foreground">{children}</p>
);

interface ProblemProps {
  mascot: MascotState;
  tone: "error" | "warning";
  children: ReactNode;
}

function Problem({ mascot, tone, children }: ProblemProps) {
  return (
    <Alert
      className={cn(
        "flex items-center gap-3",
        tone === "error" ? "text-destructive" : "border-amber-200 bg-amber-50 text-amber-900",
      )}
    >
      {/* Wrapped because Alert forces the size of a direct svg child. */}
      <span className="shrink-0">
        <Mascot size={40} state={mascot} decorative />
      </span>
      <p>{children}</p>
    </Alert>
  );
}

interface Props {
  turn: Turn;
  isLast: boolean;
  canRetry: boolean;
  onRetry: () => void;
}

function isCode(code: string, run: Turn["run"], failure: Turn["failure"]): boolean {
  return run.error?.code === code || (failure instanceof ApiError && failure.code === code);
}

/** Everything that went wrong or ended early for one turn, in Vietnamese. */
export function TurnProblem({ turn, isLast, canRetry, onRetry }: Props) {
  const { run, failure, stored } = turn;
  if (stored !== null) {
    const note = STORED_NOTE[stored.status];
    return note === undefined ? null : <Note>{note}</Note>;
  }
  const message = failure !== null ? describeHttpFailure(failure) : run.error?.message;
  const result = outcome(run);
  const note = result === null ? undefined : OUTCOME_NOTE[result];
  const quotaExceeded = isCode("quota_exceeded", run, failure);
  const blocked = isCode("input_blocked", run, failure);
  return (
    <>
      {message !== undefined && (
        <Problem
          mascot={blocked ? "refuse" : "error"}
          tone={quotaExceeded ? "warning" : "error"}
        >
          {message}
        </Problem>
      )}
      {quotaExceeded && <Note>{describeQuotaReset()}</Note>}
      {failure instanceof ApiError && failure.status === 401 && <LoginLink />}
      {run.error?.retryable === true && isLast && (
        <Button type="button" variant="outline" className="self-start" onClick={onRetry} disabled={!canRetry}>
          Thử lại
        </Button>
      )}
      {note !== undefined && <Note>{note}</Note>}
      {!isSaved(turn) && <Note>Tin nhắn này chưa được lưu vào lịch sử.</Note>}
    </>
  );
}
