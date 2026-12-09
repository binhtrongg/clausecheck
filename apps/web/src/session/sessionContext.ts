import { createContext, useContext } from "react";
import type { Me } from "../api/types";

export interface SessionApi {
  /** Null until the first /api/me answer arrives. */
  me: Me | null;
  loadFailed: boolean;
  /** Applies the remaining-question count from a quota_update event. */
  setQuestionsRemaining: (remaining: number) => void;
  logout: () => Promise<void>;
}

export const SessionContext = createContext<SessionApi | null>(null);

export function useSession(): SessionApi {
  const api = useContext(SessionContext);
  if (api === null) throw new Error("useSession must be used inside SessionProvider");
  return api;
}
