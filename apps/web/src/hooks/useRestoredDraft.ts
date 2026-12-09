import { useEffect, useRef, useState } from "react";
import { isSaved, type Turn } from "../chat/turns";

/**
 * The composer text. A turn the server did not store (quota, guard, HTTP rejection) would
 * vanish on reload, so its text goes back to the composer for editing and resending.
 */
export function useRestoredDraft(turns: readonly Turn[], busy: boolean) {
  const [draft, setDraft] = useState("");
  const restoredTurnId = useRef<string | null>(null);
  const lastTurn = turns[turns.length - 1];

  useEffect(() => {
    if (busy || lastTurn === undefined || isSaved(lastTurn)) return;
    if (restoredTurnId.current === lastTurn.id) return;
    restoredTurnId.current = lastTurn.id;
    setDraft((current) => (current === "" ? lastTurn.question : current));
  }, [busy, lastTurn]);

  return [draft, setDraft] as const;
}
