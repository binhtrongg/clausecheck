import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AlertDialog } from "radix-ui";
import { acceptConsent } from "../api/client";
import { describeHttpFailure } from "../chat/failureMessages";
import { meQuery } from "../api/queries";
import { useSession } from "../session/sessionContext";
import type { ConsentStatus } from "../api/types";
import { Button } from "@/components/ui/button";

interface DialogProps {
  notice: ConsentStatus["notice"];
  onDecline: () => void;
}

function ConsentDialog({ notice, onDecline }: DialogProps) {
  const queryClient = useQueryClient();
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const accept = async () => {
    setSaving(true);
    setProblem(null);
    try {
      await acceptConsent(notice.version);
    } catch (error) {
      setProblem(describeHttpFailure(error instanceof Error ? error : new Error(String(error))));
    } finally {
      // Also after a failure: the notice may have changed since it was shown.
      await queryClient.invalidateQueries({ queryKey: meQuery.queryKey });
      setSaving(false);
    }
  };

  return (
    // Escape counts as declining; a click outside does nothing.
    <AlertDialog.Root open onOpenChange={(open) => !open && onDecline()}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 flex max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 flex-col gap-4 overflow-y-auto rounded-xl border bg-background p-5 shadow-lg">
          <AlertDialog.Title className="text-lg font-semibold">
            Trước khi bạn dùng thử
          </AlertDialog.Title>
          <AlertDialog.Description>{notice.text}</AlertDialog.Description>
          <a
            className="self-start text-sm underline underline-offset-4"
            href={notice.policy_url}
            target="_blank"
            rel="noreferrer"
          >
            Chính sách dữ liệu
          </a>
          {problem !== null && (
            <p role="alert" className="text-sm text-destructive">
              {problem}
            </p>
          )}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <AlertDialog.Cancel asChild>
              <Button type="button" variant="outline" size="lg">
                Không đồng ý
              </Button>
            </AlertDialog.Cancel>
            <Button type="button" size="lg" disabled={saving} onClick={() => void accept()}>
              Đồng ý
            </Button>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}

/** Asks for consent to the data notice; whoever declines can read but not send. */
export function ConsentGate() {
  const { me } = useSession();
  // The version that was declined, so that a newer notice is asked about again.
  const [declined, setDeclined] = useState<string | null>(null);
  if (me === null || me.consent.accepted) return null;
  const { notice } = me.consent;
  if (declined !== notice.version) {
    return <ConsentDialog notice={notice} onDecline={() => setDeclined(notice.version)} />;
  }
  return (
    <div className="flex w-full flex-wrap items-center justify-between gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
      <p>Bạn đang ở chế độ chỉ xem: chưa đồng ý nên không gửi được câu hỏi hay file.</p>
      <Button type="button" variant="outline" size="sm" onClick={() => setDeclined(null)}>
        Xem lại thông báo
      </Button>
    </div>
  );
}
