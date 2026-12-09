import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { getMe, logout as requestLogout } from "../api/client";
import type { Me } from "../api/types";
import { SessionContext, type SessionApi } from "./sessionContext";

export function SessionProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);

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
    // A full reload drops every in-memory conversation of the signed-out user.
    window.location.assign("/");
  }, []);

  const api = useMemo<SessionApi>(
    () => ({ me, loadFailed, logout }),
    [me, loadFailed, logout],
  );
  return <SessionContext.Provider value={api}>{children}</SessionContext.Provider>;
}
