import { useCallback, useRef, useState } from "react";
import type { Citation } from "../api/types";

interface SavedFocus {
  element: HTMLElement;
  turn: Element | null;
  text: string | null;
  className: string;
}

/** Which cited article is open, and returning focus to the chip that opened it. */
export function useCitationPanel() {
  const [openCitation, setOpenCitation] = useState<Citation | null>(null);
  const savedFocus = useRef<SavedFocus | null>(null);

  const open = useCallback((citation: Citation) => {
    const active = document.activeElement;
    if (active instanceof HTMLElement) {
      savedFocus.current = {
        element: active,
        turn: active.closest("article"),
        text: active.textContent,
        className: active.className,
      };
    }
    setOpenCitation(citation);
  }, []);

  const close = useCallback(() => {
    setOpenCitation(null);
    requestAnimationFrame(() => {
      const saved = savedFocus.current;
      if (!saved) return;
      // The chip may have been re-rendered while the panel was open; find its twin.
      const twin = [...(saved.turn?.querySelectorAll("button") ?? [])].find(
        (button) => button.textContent === saved.text && button.className === saved.className,
      );
      (saved.element.isConnected ? saved.element : twin)?.focus();
      savedFocus.current = null;
    });
  }, []);

  return { openCitation, open, close };
}
