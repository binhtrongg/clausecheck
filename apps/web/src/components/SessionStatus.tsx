import { useChat } from "../chat/chatContext";
import { useSession } from "../session/sessionContext";
import { LoginLink } from "./LoginLink";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** Remaining questions today, plus sign-in or sign-out. */
export function SessionStatus({ className }: { className?: string }) {
  const { me, logout } = useSession();
  const { state } = useChat();
  if (me === null) return null;
  // A quota_update from this session is newer than the count /api/me returned at load.
  const remaining = state.quotaRemaining ?? me.quota.questions_remaining;
  return (
    <div className={cn("flex flex-col gap-1.5 text-[13px] text-muted-foreground", className)}>
      <span role="status">Còn {remaining} lượt hỏi hôm nay</span>
      {me.kind === "guest" ? (
        <LoginLink />
      ) : (
        <>
          <span className="truncate">{me.name ?? me.email}</span>
          <Button
            type="button"
            variant="link"
            className="h-auto self-start p-0 text-[13px]"
            onClick={() => void logout()}
          >
            Đăng xuất
          </Button>
        </>
      )}
    </div>
  );
}
