import { createContext, useContext } from "react";
import type { Me } from "../api/types";

export interface SessionApi {
  /** Null until the first /api/me answer arrives. */
  me: Me | null;
  loadFailed: boolean;
  /** Changes on logout; key the signed-in UI on it so no state outlives the session. */
  sessionId: number;
  logout: () => Promise<void>;
}

export const SessionContext = createContext<SessionApi | null>(null);

export function useSession(): SessionApi {
  const api = useContext(SessionContext);
  if (api === null) throw new Error("useSession must be used inside SessionProvider");
  return api;
}
