import { useSyncExternalStore } from "react";

const subscribe = () => () => {};

/** False on the server and until React has taken over the page. */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
}
