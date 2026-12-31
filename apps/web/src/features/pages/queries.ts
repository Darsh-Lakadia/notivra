import { queryOptions } from "@tanstack/react-query";

import { listFavorites, listPages, listSharedPages } from "@/lib/api/generated/sdk.gen";
import type { PageNode } from "@/lib/api/generated/types.gen";

const LIMIT = 500;

/** Every list of pages in the sidebar has a key that starts like this. */
export const pageListsKey = (workspaceId: string) => ["pages", workspaceId] as const;

export const levelKey = (workspaceId: string, parentId: string | null) =>
  [...pageListsKey(workspaceId), "level", parentId] as const;

export const favoritesKey = (workspaceId: string) =>
  [...pageListsKey(workspaceId), "favorites"] as const;

export const sharedKey = (workspaceId: string) => [...pageListsKey(workspaceId), "shared"] as const;

/** For requests that the server makes as the visitor. */
interface RequestOptions {
  headers?: { cookie: string };
  cache?: "no-store";
}

interface Part {
  data: PageNode[];
  next_cursor?: string | null;
}

async function fetchAll(fetchPart: (cursor: string | null) => Promise<Part>): Promise<PageNode[]> {
  const pages: PageNode[] = [];
  let cursor: string | null = null;
  do {
    const part: Part = await fetchPart(cursor);
    pages.push(...part.data);
    cursor = part.next_cursor ?? null;
  } while (cursor);
  return pages;
}

/** The pages right below a page, or at the top of the workspace. */
export const fetchLevel = (
  workspaceId: string,
  parentId: string | null,
  options: RequestOptions = {},
) =>
  fetchAll(async (cursor) => {
    const { data } = await listPages({
      ...options,
      path: { workspace_id: workspaceId },
      query: { parent_id: parentId, cursor, limit: LIMIT },
      throwOnError: true,
    });
    return data;
  });

export const fetchFavorites = (workspaceId: string, options: RequestOptions = {}) =>
  fetchAll(async (cursor) => {
    const { data } = await listFavorites({
      ...options,
      path: { workspace_id: workspaceId },
      query: { cursor },
      throwOnError: true,
    });
    return data;
  });

export const levelOptions = (workspaceId: string, parentId: string | null) =>
  queryOptions({
    queryKey: levelKey(workspaceId, parentId),
    queryFn: () => fetchLevel(workspaceId, parentId),
  });

/** Pages shared with the user that the tree does not show, because the page above is not. */
export const sharedOptions = (workspaceId: string) =>
  queryOptions({
    queryKey: sharedKey(workspaceId),
    queryFn: async () => {
      const { data } = await listSharedPages({
        path: { workspace_id: workspaceId },
        throwOnError: true,
      });
      return data;
    },
  });

export const favoritesOptions = (workspaceId: string) =>
  queryOptions({
    queryKey: favoritesKey(workspaceId),
    queryFn: () => fetchFavorites(workspaceId),
  });
