"use client";

import { useSyncExternalStore } from "react";

function subscribeToHash(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

/** The token from a link in an email. It comes after the "#", which browsers never send to a server. Null while rendering. */
export function useTokenFromHash(): string | null {
  return useSyncExternalStore(
    subscribeToHash,
    () => new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "",
    () => null,
  );
}
