import { ApiError } from "../api/errors";
import { describeQuotaReset } from "../chat/quotaReset";
import { describeHttpFailure } from "../chat/failureMessages";
import { outcome } from "../chat/selectors";
import { isSaved, type Turn } from "../chat/turns";
import { LoginLink } from "./LoginLink";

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

interface Props {
  turn: Turn;
  isLast: boolean;
  canRetry: boolean;
  onRetry: () => void;
}

/** Everything that went wrong or ended early for one turn, in Vietnamese. */
export function TurnProblem({ turn, isLast, canRetry, onRetry }: Props) {
  const { run, failure, stored } = turn;
  if (stored !== null) {
    const note = STORED_NOTE[stored.status];
    return note === undefined ? null : <p className="turn-note">{note}</p>;
  }
  const message = failure !== null ? describeHttpFailure(failure) : run.error?.message;
  const result = outcome(run);
  const note = result === null ? undefined : OUTCOME_NOTE[result];
  const needsLogin = failure instanceof ApiError && failure.status === 401;
  const retryable = run.error?.retryable === true && isLast;
  const quotaExceeded = run.error?.code === "quota_exceeded" || (failure instanceof ApiError && failure.code === "quota_exceeded");
  return (
    <>
      {message !== undefined && (
        <p role="alert" className={quotaExceeded ? "turn-warning" : "turn-error"}>
          {quotaExceeded && <span aria-hidden="true">⚠ </span>}{message}
        </p>
      )}
      {quotaExceeded && <p className="turn-note">{describeQuotaReset()}</p>}
      {needsLogin && <LoginLink />}
      {retryable && (
        <button type="button" onClick={onRetry} disabled={!canRetry}>
          Thử lại
        </button>
      )}
      {note !== undefined && <p className="turn-note">{note}</p>}
      {!isSaved(turn) && <p className="turn-note">Tin nhắn này chưa được lưu vào lịch sử.</p>}
    </>
  );
}
