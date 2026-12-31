import { expect, test } from "vitest";

import type { PageNode } from "@/lib/api/generated/types.gen";

import { insertPage, placeForDrop, placeForKey, toRows } from "./tree";

const page = (id: string, parent_id: string | null = null, has_children = false): PageNode => ({
  id,
  parent_id,
  kind: "page",
  has_children,
  title: id,
  icon: null,
  icon_file_id: null,
  access: "full_access",
});

// a, with a1 and a2 in it, then b, with the closed b1, then c.
const LEVELS = new Map<string | null, PageNode[]>([
  [null, [page("a", null, true), page("b", null, true), page("c")]],
  ["a", [page("a1", "a"), page("a2", "a")]],
  ["b", [page("b1", "b", true)]],
]);
const rows = toRows((id) => LEVELS.get(id), new Set(["a", "b", "c", "gone"]));

test("expanded pages are followed by the pages in them", () => {
  const lines = rows.map(({ page: { id }, depth, expanded }) => [id, depth, expanded]);

  expect(lines).toEqual([
    ["a", 0, true],
    ["a1", 1, false],
    ["a2", 1, false],
    ["b", 0, true],
    ["b1", 1, false],
    ["c", 0, false],
  ]);
  expect(rows[2]).toMatchObject({ position: 2, siblings: 2 });
});

test("an expanded page whose content is not loaded yet shows nothing below it", () => {
  const closed = toRows((id) => (id === null ? LEVELS.get(null) : undefined), new Set(["a"]));

  expect(closed.map((row) => row.page.id)).toEqual(["a", "b", "c"]);
});

test.each([
  ["c", "a", "before", { parentId: null, afterId: null }],
  ["c", "b", "before", { parentId: null, afterId: "a" }],
  ["a", "b", "before", { parentId: null, afterId: null }],
  ["c", "a1", "after", { parentId: "a", afterId: "a1" }],
  ["c", "a", "after", { parentId: "a", afterId: null }],
  ["c", "b1", "inside", { parentId: "b1", afterId: undefined }],
  ["a2", "c", "after", { parentId: null, afterId: "c" }],
] as const)("dropping %s on %s (%s)", (moved, over, zone, place) => {
  expect(placeForDrop(rows, moved, over, zone)).toEqual(place);
});

test("a page cannot be dropped on itself or on something in it", () => {
  expect(placeForDrop(rows, "a", "a", "after")).toBeNull();
  expect(placeForDrop(rows, "a", "a2", "before")).toBeNull();
  expect(placeForDrop(rows, "a", "a2", "inside")).toBeNull();
});

test.each([
  ["c", "up", { parentId: null, afterId: "a" }],
  ["b", "up", { parentId: null, afterId: null }],
  ["a", "up", null],
  ["a", "down", { parentId: null, afterId: "b" }],
  ["c", "down", null],
  ["c", "right", { parentId: "b", afterId: undefined }],
  ["a", "right", null],
  ["a1", "left", { parentId: null, afterId: "a" }],
  ["a", "left", null],
] as const)("moving %s %s with the keyboard", (moved, direction, place) => {
  expect(placeForKey(rows, moved, direction)).toEqual(place);
});

test("pages are inserted first, after another page, or last", () => {
  const level = [page("x"), page("y")];
  const ids = (afterId: string | null | undefined, id = "new") =>
    insertPage(level, page(id), afterId).map((item) => item.id);

  expect(ids(null)).toEqual(["new", "x", "y"]);
  expect(ids("x")).toEqual(["x", "new", "y"]);
  expect(ids(undefined)).toEqual(["x", "y", "new"]);
  expect(ids("y", "x")).toEqual(["y", "x"]);
});
