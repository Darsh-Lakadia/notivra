"use client";

import { useCurrentUser } from "./use-current-user";

/** Formats timestamps from the API the way the user chose, or else the way the browser does. */
export function useFormatDate(options: Intl.DateTimeFormatOptions): (timestamp: string) => string {
  const { locale, timezone } = useCurrentUser();
  const format = new Intl.DateTimeFormat(locale ?? undefined, {
    ...options,
    ...(timezone && { timeZone: timezone }),
  });
  return (timestamp) => format.format(new Date(timestamp));
}
