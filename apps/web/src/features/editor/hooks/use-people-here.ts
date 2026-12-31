"use client";

import { useCallback, useRef, useSyncExternalStore } from "react";

import type { DocumentConnection, Person } from "../connection";

const NOBODY: Person[] = [];

const isPerson = (value: unknown): value is Person =>
  typeof value === "object" &&
  value !== null &&
  typeof (value as Person).id === "string" &&
  typeof (value as Person).name === "string";

/** The other people on the page, each once, in the order they came. */
export function usePeopleHere(connection: DocumentConnection | null, ownId: string): Person[] {
  const cache = useRef<{ key: string; people: Person[] }>({ key: "", people: NOBODY });

  const subscribe = useCallback(
    (onChange: () => void) => {
      if (!connection) return () => undefined;
      connection.awareness.on("change", onChange);
      return () => connection.awareness.off("change", onChange);
    },
    [connection],
  );
  const getSnapshot = useCallback(() => {
    if (!connection) return NOBODY;
    const people = new Map<string, Person>();
    for (const state of connection.awareness.getStates().values()) {
      const user: unknown = state.user;
      if (isPerson(user) && user.id !== ownId && !people.has(user.id)) people.set(user.id, user);
    }
    const list = [...people.values()];
    const key = list.map(({ id, name }) => `${id}:${name}`).join(",");
    // The same list, so that React does not draw it again.
    if (key !== cache.current.key) cache.current = { key, people: list };
    return cache.current.people;
  }, [connection, ownId]);

  return useSyncExternalStore(subscribe, getSnapshot, () => NOBODY);
}
