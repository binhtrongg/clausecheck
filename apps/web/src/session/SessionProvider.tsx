import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { getMe, logout as requestLogout } from "../api/client";
import type { Me } from "../api/types";
import { SessionContext, type SessionApi } from "./sessionContext";

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [sessionId, setSessionId] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getMe(controller.signal)
      .then(setMe)
      .catch(() => {
        // An aborted request is an unmount, not a failure.
        if (!controller.signal.aborted) setLoadFailed(true);
      });
    return () => controller.abort();
  }, []);

  const logout = useCallback(async () => {
    await requestLogout();
    // Keying the app on sessionId remounts it, which drops every in-memory conversation
    // of the signed-out user without a page reload.
    setSessionId((current) => current + 1);
    setMe(await getMe());
  }, []);

  const api = useMemo<SessionApi>(
    () => ({ me, loadFailed, sessionId, logout }),
    [me, loadFailed, sessionId, logout],
  );
  return <SessionContext.Provider value={api}>{children}</SessionContext.Provider>;
}
