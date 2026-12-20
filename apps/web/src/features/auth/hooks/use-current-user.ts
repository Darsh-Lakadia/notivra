"use client";

import { useSuspenseQuery } from "@tanstack/react-query";

import { getCurrentUserOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { CurrentUser } from "@/lib/api/generated/types.gen";

/** The signed-in user. The layout of the app puts it in the cache before anything renders. */
export function useCurrentUser(): CurrentUser {
  return useSuspenseQuery(getCurrentUserOptions()).data;
}
