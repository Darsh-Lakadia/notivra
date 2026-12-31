import type { Route } from "next";

import type { SearchContentData } from "@/lib/api/generated/types.gen";

export type Scope = "workspace" | "all";
export type Kind = "any" | "page" | "database";
export type Edited = "any" | "week" | "month" | "year";
export type Sort = "relevance" | "edited";

export interface SearchFilters {
  q: string;
  scope: Scope;
  kind: Kind;
  edited: Edited;
  /** A user ID, or "" for anyone. */
  by: string;
  archived: boolean;
  sort: Sort;
}

const DAYS: Record<Exclude<Edited, "any">, number> = { week: 7, month: 30, year: 365 };

const oneOf = <T extends string>(value: string | null, values: readonly T[], fallback: T): T =>
  values.includes(value as T) ? (value as T) : fallback;

/** The filters as the address of the results page has them. */
export function readFilters(params: URLSearchParams): SearchFilters {
  return {
    q: params.get("q") ?? "",
    scope: oneOf(params.get("in"), ["workspace", "all"], "workspace"),
    kind: oneOf(params.get("type"), ["any", "page", "database"], "any"),
    edited: oneOf(params.get("edited"), ["any", "week", "month", "year"], "any"),
    by: params.get("by") ?? "",
    archived: params.get("archived") === "1",
    sort: oneOf(params.get("sort"), ["relevance", "edited"], "relevance"),
  };
}

export function writeFilters(filters: SearchFilters): string {
  const params = new URLSearchParams();
  if (filters.q) params.set("q", filters.q);
  if (filters.scope !== "workspace") params.set("in", filters.scope);
  if (filters.kind !== "any") params.set("type", filters.kind);
  if (filters.edited !== "any") params.set("edited", filters.edited);
  if (filters.by) params.set("by", filters.by);
  if (filters.archived) params.set("archived", "1");
  if (filters.sort !== "relevance") params.set("sort", filters.sort);
  return params.toString();
}

/** The query for the API. `now` is passed in so that the result does not change while typing. */
export function toQuery(
  filters: SearchFilters,
  workspaceId: string,
  now: number,
): NonNullable<SearchContentData["query"]> {
  return {
    q: filters.q.trim(),
    limit: 50,
    sort: filters.sort,
    include_archived: filters.archived,
    ...(filters.scope === "workspace" && { workspace_id: workspaceId }),
    ...(filters.kind !== "any" && { kind: filters.kind }),
    ...(filters.by && { edited_by: filters.by }),
    ...(filters.edited !== "any" && {
      edited_after: new Date(now - DAYS[filters.edited] * 24 * 3600 * 1000).toISOString(),
    }),
  };
}

/** The results page, for these words. */
export const resultsHref = (workspaceId: string, q: string) =>
  `/w/${workspaceId}/search?${new URLSearchParams({ q }).toString()}` as Route;
