import type { ReactNode } from "react";
import { ApiError } from "../api/errors";
import { describeQuotaReset } from "../chat/quotaReset";
import { describeHttpFailure } from "../chat/failureMessages";
import { outcome } from "../chat/selectors";
import { isSaved, type Turn } from "../chat/turns";
import { LoginLink } from "./LoginLink";
import type { MascotState } from "./Mascot";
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

function Problem({ tone, children }: { tone: "error" | "warning"; children: ReactNode }) {
  return (
    <Alert
      // grid-cols-1: the Alert reserves an icon column that this one does not use.
      className={cn(
        "grid-cols-1",
        tone === "error" ? "text-destructive" : "border-amber-200 bg-amber-50 text-amber-900",
      )}
    >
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

function problemMessage({ run, failure }: Turn): string | undefined {
  return failure !== null ? describeHttpFailure(failure) : run.error?.message;
}

/** The face Đam makes for a turn that failed or was refused; null when nothing went wrong. */
export function problemMood(turn: Turn): MascotState | null {
  if (turn.stored !== null || problemMessage(turn) === undefined) return null;
  return isCode("input_blocked", turn.run, turn.failure) ? "refuse" : "error";
}

/** Everything that went wrong or ended early for one turn, in Vietnamese. */
export function TurnProblem({ turn, isLast, canRetry, onRetry }: Props) {
  const { run, failure, stored } = turn;
  if (stored !== null) {
    const note = STORED_NOTE[stored.status];
    return note === undefined ? null : <Note>{note}</Note>;
  }
  const message = problemMessage(turn);
  const result = outcome(run);
  const note = result === null ? undefined : OUTCOME_NOTE[result];
  const quotaExceeded = isCode("quota_exceeded", run, failure);
  return (
    <>
      {message !== undefined && (
        <Problem tone={quotaExceeded ? "warning" : "error"}>{message}</Problem>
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
