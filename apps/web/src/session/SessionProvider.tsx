import { useCallback, useMemo, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { logout as requestLogout } from "../api/client";
import { meQuery } from "../api/queries";
import { SessionContext, type SessionApi } from "./sessionContext";

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { data: me = null, isError: loadFailed } = useQuery(meQuery);
  const [sessionId, setSessionId] = useState(0);

  const logout = useCallback(async () => {
    await requestLogout();
    // Everything cached belongs to the signed-out user; keying the app on sessionId also
    // drops the in-memory chat, so no state outlives the session and no reload is needed.
    void queryClient.resetQueries();
    setSessionId((current) => current + 1);
    await navigate({ to: "/", replace: true });
  }, [navigate, queryClient]);

  const api = useMemo<SessionApi>(
    () => ({ me, loadFailed, sessionId, logout }),
    [me, loadFailed, sessionId, logout],
  );
  return <SessionContext.Provider value={api}>{children}</SessionContext.Provider>;
}
