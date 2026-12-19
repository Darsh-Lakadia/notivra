import { expect, it } from "vitest";

import { safeNext } from "./safe-next";

it.each(["/home", "/w/1/p/2?view=board#block"])("keeps %s", (next) => {
  expect(safeNext(next)).toBe(next);
});

it.each([
  undefined,
  "",
  ["/a", "/b"],
  "https://evil.example",
  "//evil.example",
  "/\\evil.example",
  "/\t/evil.example",
  "javascript:alert(1)",
])("replaces %j with the home page", (next) => {
  expect(safeNext(next)).toBe("/home");
});
