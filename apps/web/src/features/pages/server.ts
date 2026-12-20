import "server-only";

import { cache } from "react";

import { getPage } from "@/lib/api/generated/sdk.gen";
import type { PageNode, PageResponse } from "@/lib/api/generated/types.gen";
import { asVisitor } from "@/lib/api/session.server";

import { fetchFavorites, fetchLevel } from "./queries";

/** A page with its breadcrumbs, or null when the visitor has no access to it. */
export const getPageDetails = cache(async (pageId: string): Promise<PageResponse | null> => {
  const { data, error, response } = await getPage({
    ...(await asVisitor()),
    path: { page_id: pageId },
  });
  if (data) return data;
  // 422: the address does not contain an ID.
  if (response && [401, 404, 422].includes(response.status)) return null;
  throw new Error("The page could not be loaded.", { cause: error });
});

/** What the sidebar shows before anything is expanded. */
export async function getSidebarPages(
  workspaceId: string,
): Promise<{ topLevel: PageNode[]; favorites: PageNode[] }> {
  const visitor = await asVisitor();
  const [topLevel, favorites] = await Promise.all([
    fetchLevel(workspaceId, null, visitor),
    fetchFavorites(workspaceId, visitor),
  ]);
  return { topLevel, favorites };
}
