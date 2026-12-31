import { expect, it } from "vitest";

import { readFilters, toQuery, writeFilters } from "./filters";

it("reads and writes the address", () => {
  const filters = readFilters(new URLSearchParams("q=plan&in=all&type=database&archived=1"));

  expect(filters).toEqual({
    q: "plan",
    scope: "all",
    kind: "database",
    edited: "any",
    by: "",
    archived: true,
    sort: "relevance",
  });
  expect(writeFilters(filters)).toBe("q=plan&in=all&type=database&archived=1");
});

it("ignores values it does not know", () => {
  expect(readFilters(new URLSearchParams("type=video&sort=random"))).toMatchObject({
    kind: "any",
    sort: "relevance",
  });
});

it("builds the query for the API", () => {
  const now = Date.UTC(2026, 11, 31);
  const filters = readFilters(new URLSearchParams("q= plan &edited=week&by=u1"));

  expect(toQuery(filters, "w1", now)).toEqual({
    q: "plan",
    limit: 50,
    sort: "relevance",
    include_archived: false,
    workspace_id: "w1",
    edited_by: "u1",
    edited_after: "2026-12-24T00:00:00.000Z",
  });
});
