import { useCallback, useEffect, useRef, useState } from "react";
import type { Citation } from "../api/types";
import type { ChipOrigin } from "../components/Citation";

interface OpenPanel {
  citation: Citation;
  /** The chip that opened the panel; focus goes back to it on close. */
  origin: ChipOrigin | undefined;
}

/** Which cited article is open, and returning focus to the chip that opened it. */
export function useCitationPanel() {
  const [panel, setPanel] = useState<OpenPanel | null>(null);
  const returnTo = useRef<ChipOrigin | undefined>(undefined);
  // Chips register themselves, so a chip that re-rendered is found by key, not by DOM search.
  const chips = useRef(new Map<string, HTMLElement>());

  const open = useCallback((citation: Citation, origin?: ChipOrigin) => {
    setPanel({ citation, origin });
  }, []);

  const close = useCallback(() => {
    returnTo.current = panel?.origin;
    setPanel(null);
  }, [panel]);

  const registerChip = useCallback((key: string, element: HTMLElement | null) => {
    if (element === null) chips.current.delete(key);
    else chips.current.set(key, element);
  }, []);

  useEffect(() => {
    if (panel !== null || returnTo.current === undefined) return;
    const { element, key } = returnTo.current;
    // The same article can be cited many times, so the used chip wins over the key.
    (element.isConnected ? element : chips.current.get(key))?.focus();
    returnTo.current = undefined;
  }, [panel]);

  return { openCitation: panel?.citation ?? null, open, close, registerChip };
}
