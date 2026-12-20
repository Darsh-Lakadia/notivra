"use client";

import { useSuspenseQuery } from "@tanstack/react-query";

import { getPageOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { PageResponse } from "@/lib/api/generated/types.gen";

/** An open page. Its route puts it in the cache before anything renders. */
export function usePage(pageId: string): PageResponse {
  return useSuspenseQuery(getPageOptions({ path: { page_id: pageId } })).data;
}
