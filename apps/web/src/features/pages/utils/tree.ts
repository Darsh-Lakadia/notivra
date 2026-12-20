import type { PageNode } from "@/lib/api/generated/types.gen";

/** The loaded pages below a page, or at the top for null. Undefined while they are not loaded. */
export type GetLevel = (parentId: string | null) => PageNode[] | undefined;

/** One visible line of the tree. */
export interface TreeRow {
  page: PageNode;
  depth: number;
  expanded: boolean;
  /** Place among the pages with the same parent, from 1. */
  position: number;
  siblings: number;
}

/** A place in the tree. `afterId` is null for the first place and undefined for the last. */
export interface Place {
  parentId: string | null;
  afterId: string | null | undefined;
}

/** The part of a line that the pointer is over. */
export type Zone = "before" | "inside" | "after";

export type Direction = "up" | "down" | "left" | "right";

export function toRows(getLevel: GetLevel, expandedIds: ReadonlySet<string>): TreeRow[] {
  const rows: TreeRow[] = [];
  const addLevel = (parentId: string | null, depth: number) => {
    const level = getLevel(parentId) ?? [];
    level.forEach((page, index) => {
      const expanded = page.has_children && expandedIds.has(page.id);
      rows.push({ page, depth, expanded, position: index + 1, siblings: level.length });
      if (expanded) addLevel(page.id, depth + 1);
    });
  };
  addLevel(null, 0);
  return rows;
}

function siblingsOf(rows: TreeRow[], page: PageNode): PageNode[] {
  return rows.map((row) => row.page).filter(({ parent_id }) => parent_id === page.parent_id);
}

function isBelow(rows: TreeRow[], page: PageNode, ancestorId: string): boolean {
  const parents = new Map(rows.map((row) => [row.page.id, row.page.parent_id]));
  let id: string | null | undefined = page.id;
  while (id) {
    if (id === ancestorId) return true;
    id = parents.get(id);
  }
  return false;
}

/** Where a page goes when it is dropped on a line. Null when it cannot go there. */
export function placeForDrop(
  rows: TreeRow[],
  movedId: string,
  overId: string,
  zone: Zone,
): Place | null {
  const over = rows.find((row) => row.page.id === overId);
  if (!over || isBelow(rows, over.page, movedId)) return null;
  if (zone === "inside") return { parentId: overId, afterId: undefined };
  // The line below an expanded page is above its first child.
  if (zone === "after" && over.expanded) return { parentId: overId, afterId: null };

  const parentId = over.page.parent_id;
  if (zone === "after") return { parentId, afterId: overId };
  const others = siblingsOf(rows, over.page).filter(({ id }) => id !== movedId);
  const index = others.findIndex(({ id }) => id === overId);
  return { parentId, afterId: others[index - 1]?.id ?? null };
}

/** Where a page goes with the keyboard: up, down, into the page above it, or out of its parent. */
export function placeForKey(rows: TreeRow[], movedId: string, direction: Direction): Place | null {
  const moved = rows.find((row) => row.page.id === movedId)?.page;
  if (!moved) return null;
  const siblings = siblingsOf(rows, moved);
  const index = siblings.findIndex(({ id }) => id === movedId);
  const previous = siblings[index - 1];
  const next = siblings[index + 1];

  switch (direction) {
    case "up":
      return previous
        ? { parentId: moved.parent_id, afterId: siblings[index - 2]?.id ?? null }
        : null;
    case "down":
      return next ? { parentId: moved.parent_id, afterId: next.id } : null;
    case "right":
      return previous ? { parentId: previous.id, afterId: undefined } : null;
    case "left": {
      const parent = rows.find((row) => row.page.id === moved.parent_id)?.page;
      return parent ? { parentId: parent.parent_id, afterId: parent.id } : null;
    }
  }
}

/** Put a page into a list, following the rules of `Place.afterId`. */
export function insertPage(level: PageNode[], page: PageNode, afterId: Place["afterId"]) {
  const others = level.filter(({ id }) => id !== page.id);
  if (afterId === null) return [page, ...others];
  const index = others.findIndex(({ id }) => id === afterId);
  if (index === -1) return [...others, page];
  return [...others.slice(0, index + 1), page, ...others.slice(index + 1)];
}
