"use client";

import { type RefObject, useCallback, useLayoutEffect, useRef, useSyncExternalStore } from "react";
import type * as Y from "yjs";

/**
 * Connects a text field with a text that several people can change at once. The cursor stays where
 * it is when someone else types before it.
 */
export function useSharedText(
  text: Y.Text | null,
  field: RefObject<HTMLTextAreaElement | null>,
): { value: string | null; change: (value: string) => void } {
  const selection = useRef<{ start: number; end: number } | null>(null);
  const subscribe = useCallback(
    (onChange: () => void) => {
      const observe = (event: Y.YTextEvent) => {
        const element = field.current;
        if (!event.transaction.local && element && document.activeElement === element) {
          selection.current = {
            start: follow(element.selectionStart, event.delta),
            end: follow(element.selectionEnd, event.delta),
          };
        }
        onChange();
      };
      text?.observe(observe);
      return () => text?.unobserve(observe);
    },
    [text, field],
  );
  const value = useSyncExternalStore(
    subscribe,
    () => text?.toJSON() ?? null,
    () => null,
  );

  useLayoutEffect(() => {
    if (!selection.current) return;
    field.current?.setSelectionRange(selection.current.start, selection.current.end);
    selection.current = null;
  }, [value, field]);

  const change = useCallback(
    (next: string) => {
      if (text) replaceDifference(text, next);
    },
    [text],
  );
  return { value, change };
}

/** Where a position ends up after somebody else's change. */
export function follow(position: number, delta: Y.YTextEvent["delta"]): number {
  let index = 0;
  let result = position;
  for (const part of delta) {
    if (index > result) break;
    if (part.retain) index += part.retain;
    else if (typeof part.insert === "string") {
      if (index < result) result += part.insert.length;
      index += part.insert.length;
    } else if (part.delete) result -= Math.min(part.delete, result - index);
  }
  return result;
}

/** Only change the part that differs, so that simultaneous changes elsewhere in the text stay. */
export function replaceDifference(text: Y.Text, next: string): void {
  const current = text.toJSON();
  if (current === next) return;
  let start = 0;
  while (start < current.length && start < next.length && current[start] === next[start]) start++;
  // Never between the two halves of an emoji.
  if (start > 0 && isHighSurrogate(current, start - 1)) start--;
  let end = 0;
  while (
    end < current.length - start &&
    end < next.length - start &&
    current[current.length - 1 - end] === next[next.length - 1 - end]
  ) {
    end++;
  }
  if (end > 0 && isLowSurrogate(current, current.length - end)) end--;
  text.doc?.transact(() => {
    text.delete(start, current.length - end - start);
    text.insert(start, next.slice(start, next.length - end));
  });
}

const isHighSurrogate = (value: string, index: number) =>
  value.charCodeAt(index) >= 0xd800 && value.charCodeAt(index) <= 0xdbff;

const isLowSurrogate = (value: string, index: number) =>
  value.charCodeAt(index) >= 0xdc00 && value.charCodeAt(index) <= 0xdfff;
