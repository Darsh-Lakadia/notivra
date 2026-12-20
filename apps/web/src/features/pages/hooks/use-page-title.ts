"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { useUpdatePage } from "./use-update-page";

const SAVE_DELAY = 400;

/** The title while someone types. It is saved after a short pause, and when the page closes. */
export function usePageTitle(pageId: string, savedTitle: string) {
  const { mutate } = useUpdatePage(pageId);
  // What is not saved yet. A refetch must not replace it.
  const [draft, setDraft] = useState<string | null>(null);
  const pending = useRef<{ title: string; timer: number } | null>(null);

  const save = useCallback(() => {
    if (!pending.current) return;
    const { title, timer } = pending.current;
    window.clearTimeout(timer);
    pending.current = null;
    mutate(
      { path: { page_id: pageId }, body: { title } },
      { onSuccess: () => setDraft((current) => (current === title ? null : current)) },
    );
  }, [mutate, pageId]);

  useEffect(() => {
    window.addEventListener("pagehide", save);
    return () => {
      window.removeEventListener("pagehide", save);
      save();
    };
  }, [save]);

  const change = (text: string) => {
    // Titles have one line, also when several are pasted.
    const title = text.replace(/\s*\n\s*/g, " ");
    setDraft(title);
    window.clearTimeout(pending.current?.timer);
    pending.current = { title, timer: window.setTimeout(save, SAVE_DELAY) };
  };

  return { title: draft ?? savedTitle, change, save };
}
