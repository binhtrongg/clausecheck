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

  const setQuestionsRemaining = useCallback((remaining: number) => {
    setMe((current) =>
      current === null
        ? current
        : { ...current, quota: { ...current.quota, questions_remaining: remaining } },
    );
  }, []);

  const logout = useCallback(async () => {
    await requestLogout();
    // A full reload drops every in-memory conversation of the signed-out user.
    window.location.assign("/");
  }, []);

  const api = useMemo<SessionApi>(
    () => ({ me, loadFailed, setQuestionsRemaining, logout }),
    [me, loadFailed, setQuestionsRemaining, logout],
  );
  return <SessionContext.Provider value={api}>{children}</SessionContext.Provider>;
}
