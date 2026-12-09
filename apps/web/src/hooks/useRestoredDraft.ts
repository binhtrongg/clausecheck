import { useState } from "react";
import { isSaved, type Turn } from "../chat/turns";

/**
 * The composer text. A turn the server did not store (quota, guard, HTTP rejection) would
 * vanish on reload, so its text goes back to the composer for editing and resending.
 */
export function useRestoredDraft(turns: readonly Turn[], busy: boolean) {
  const [draft, setDraft] = useState("");
  const [restoredTurnId, setRestoredTurnId] = useState<string | null>(null);
  const lastTurn = turns[turns.length - 1];

  // Adjusting state while rendering (instead of in an effect) avoids a frame with the old draft.
  if (
    !busy &&
    lastTurn !== undefined &&
    !isSaved(lastTurn) &&
    restoredTurnId !== lastTurn.id
  ) {
    setRestoredTurnId(lastTurn.id);
    if (draft === "") setDraft(lastTurn.question);
  }

  return [draft, setDraft] as const;
}
