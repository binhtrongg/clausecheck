import { useEffect, useState } from "react";

/** True while `active`, but only for the first `durationMs` after it turned on. */
export function useBriefFlag(active: boolean, durationMs: number): boolean {
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(() => setExpired(true), durationMs);
    return () => clearTimeout(timer);
  }, [active, durationMs]);
  return active && !expired;
}
