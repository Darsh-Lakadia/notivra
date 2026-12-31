import type { QueryClient } from "@tanstack/react-query";

import type { PageNode, PageResponse } from "@/lib/api/generated/types.gen";

import { levelKey, pageListsKey } from "./queries";
import { insertPage, type Place } from "./utils/tree";

// The same page appears in several places: the tree, the favorites, its own view and the
// breadcrumbs of other pages. These functions change all of them without asking the server.

const DETAILS = [{ _id: "getPage" }];
const OTHER_LISTS = ["listTrash", "listArchive", "listRecentPages"];

/** Load everything that shows pages again. */
export async function refreshPages(client: QueryClient, workspaceId: string): Promise<void> {
  const keys = [pageListsKey(workspaceId), DETAILS, ...OTHER_LISTS.map((_id) => [{ _id }])];
  await Promise.all(
    keys.map(async (queryKey) => {
      // A list that is loading for the first time would not start again by itself, and what it
      // gets may be from before the change.
      await client.cancelQueries({ queryKey });
      await client.invalidateQueries({ queryKey });
    }),
  );
}

export function patchPage(
  client: QueryClient,
  workspaceId: string,
  pageId: string,
  fields: Partial<Pick<PageNode, "title" | "icon" | "icon_file_id" | "has_children">> &
    Partial<Pick<PageResponse, "cover" | "full_width" | "is_locked">>,
): void {
  const patch = <T extends { id: string }>(page: T): T =>
    page.id === pageId ? { ...page, ...fields } : page;
  client.setQueriesData<PageNode[]>({ queryKey: pageListsKey(workspaceId) }, (pages) =>
    pages?.map(patch),
  );
  client.setQueriesData<PageResponse>(
    { queryKey: DETAILS },
    (page) => page && { ...patch(page), breadcrumbs: page.breadcrumbs.map(patch) },
  );
}

/** Show a page in the tree, at a new place if it is there already. */
export function placePage(
  client: QueryClient,
  workspaceId: string,
  page: PageNode,
  { parentId, afterId }: Place,
): void {
  if (parentId !== page.parent_id) {
    const left = client.setQueryData<PageNode[]>(levelKey(workspaceId, page.parent_id), (level) =>
      level?.filter(({ id }) => id !== page.id),
    );
    if (page.parent_id && left?.length === 0) {
      patchPage(client, workspaceId, page.parent_id, { has_children: false });
    }
  }
  // A level that is not loaded yet gets the page from the server later.
  client.setQueryData<PageNode[]>(
    levelKey(workspaceId, parentId),
    (level) => level && insertPage(level, { ...page, parent_id: parentId }, afterId),
  );
  if (parentId) patchPage(client, workspaceId, parentId, { has_children: true });
}
