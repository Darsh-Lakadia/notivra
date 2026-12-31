"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import type { Route } from "next";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { PageIcon, pageHref, timeAgo, titleOf } from "@/features/pages";
import { useWorkspace } from "@/features/workspaces";
import { useDebounced } from "@/hooks/use-debounced";
import {
  listMembersOptions,
  searchContentOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { errorMessage } from "@/lib/api/problem";

import {
  type Edited,
  type Kind,
  readFilters,
  type Scope,
  type SearchFilters,
  type Sort,
  toQuery,
  writeFilters,
} from "../utils/filters";
import { Snippet } from "../utils/snippet";

const ANYONE = "anyone";

/** Every match, with filters. The filters are in the address, so a search can be shared. */
export function SearchResults() {
  const workspace = useWorkspace();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const filters = readFilters(new URLSearchParams(params.toString()));
  const [typed, setTyped] = useState(filters.q);
  const q = useDebounced(typed.trim(), 250);
  // Fixed while the page is open, so that "the past week" does not change on every key press.
  const [now] = useState(() => Date.now());

  const change = (next: Partial<SearchFilters>) => {
    const query = writeFilters({ ...filters, ...next });
    router.replace(`${pathname}${query ? `?${query}` : ""}` as Route, { scroll: false });
  };

  useEffect(() => {
    if (q !== filters.q) change({ q });
    // Only the words decide this. The other filters change the address themselves.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const results = useQuery({
    ...searchContentOptions({ query: toQuery(filters, workspace.id, now) }),
    enabled: filters.q.trim() !== "",
    placeholderData: keepPreviousData,
  });
  const members = useQuery({
    ...listMembersOptions({ path: { workspace_id: workspace.id } }),
    enabled: workspace.role !== "guest",
  });

  return (
    <div className="mx-auto w-full max-w-3xl px-6 pt-10 pb-24 sm:px-12">
      <h1 className="mb-5 text-3xl font-bold tracking-tight">Search</h1>
      <div className="relative">
        <Search
          aria-hidden
          className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
        />
        <Input
          autoFocus
          type="search"
          aria-label="Search for"
          placeholder="Words in a title or a page"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
          className="h-10 pl-9 text-base"
        />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2" role="group" aria-label="Filters">
        <Choice
          label="Where"
          value={filters.scope}
          onChange={(scope: Scope) => change({ scope })}
          options={[
            ["workspace", workspace.name],
            ["all", "All workspaces"],
          ]}
        />
        <Choice
          label="Type"
          value={filters.kind}
          onChange={(kind: Kind) => change({ kind })}
          options={[
            ["any", "Pages and databases"],
            ["page", "Pages"],
            ["database", "Databases"],
          ]}
        />
        <Choice
          label="Edited"
          value={filters.edited}
          onChange={(edited: Edited) => change({ edited })}
          options={[
            ["any", "Edited any time"],
            ["week", "Edited in the past week"],
            ["month", "Edited in the past month"],
            ["year", "Edited in the past year"],
          ]}
        />
        {members.data && (
          <Choice
            label="Edited by"
            value={filters.by || ANYONE}
            onChange={(by: string) => change({ by: by === ANYONE ? "" : by })}
            options={[
              [ANYONE, "Edited by anyone"],
              ...members.data.data.map(
                ({ user }) => [user.id, `Edited by ${user.display_name}`] as [string, string],
              ),
            ]}
          />
        )}
        <Choice
          label="Sort"
          value={filters.sort}
          onChange={(sort: Sort) => change({ sort })}
          options={[
            ["relevance", "Best matches first"],
            ["edited", "Last edited first"],
          ]}
        />
        <label className="ml-1 flex items-center gap-2 text-sm text-muted-foreground">
          <Switch
            checked={filters.archived}
            onCheckedChange={(archived) => change({ archived })}
            size="sm"
          />
          Include archived
        </label>
      </div>

      <section aria-label="Results" aria-busy={results.isFetching} className="mt-6">
        {!filters.q.trim() && (
          <p className="py-10 text-center text-sm text-muted-foreground">
            Type a few words to search titles and everything pages say.
          </p>
        )}
        {results.isPending && filters.q.trim() && (
          <div className="flex flex-col gap-3">
            {Array.from({ length: 4 }, (_, index) => (
              <Skeleton key={index} className="h-14 w-full" />
            ))}
          </div>
        )}
        {results.isError && (
          <p role="alert" className="py-6 text-sm text-destructive">
            {errorMessage(results.error)}
          </p>
        )}
        {results.data && filters.q.trim() && (
          <>
            <p className="mb-2 text-xs text-muted-foreground" role="status">
              {results.data.length === 0
                ? `Nothing matches “${filters.q.trim()}”.`
                : results.data.length === 50
                  ? "The best 50 matches. Add words to narrow them down."
                  : `${results.data.length} ${results.data.length === 1 ? "match" : "matches"}`}
            </p>
            <ul className="flex flex-col">
              {results.data.map((result) => (
                <li key={result.id}>
                  <Link
                    href={pageHref(result.workspace_id, result.id)}
                    className="-mx-2 flex gap-3 rounded-md px-2 py-2.5 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <span className="mt-0.5">
                      <PageIcon
                        icon={result.icon}
                        fileId={result.icon_file_id}
                        kind={result.kind}
                      />
                    </span>
                    <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <span className="flex items-baseline gap-2">
                        <span className="truncate font-medium">{titleOf(result)}</span>
                        <span className="ml-auto shrink-0 text-xs text-muted-foreground">
                          {timeAgo(result.updated_at, now)}
                        </span>
                      </span>
                      {result.breadcrumbs.length > 0 && (
                        <span className="truncate text-xs text-muted-foreground">
                          {result.breadcrumbs.map(titleOf).join(" / ")}
                        </span>
                      )}
                      {result.snippet && (
                        <span className="line-clamp-2 text-sm text-muted-foreground">
                          <Snippet text={result.snippet} />
                        </span>
                      )}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  );
}

interface ChoiceProps<T extends string> {
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: [T, string][];
}

function Choice<T extends string>({ label, value, onChange, options }: ChoiceProps<T>) {
  return (
    <Select value={value} onValueChange={(next) => onChange(next as T)}>
      <SelectTrigger size="sm" aria-label={label} className="max-w-56">
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper" align="start">
        {options.map(([option, text]) => (
          <SelectItem key={option} value={option}>
            {text}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
