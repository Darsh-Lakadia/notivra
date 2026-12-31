"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Command } from "cmdk";
import { Clock, CornerDownLeft, Search } from "lucide-react";
import type { Route } from "next";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { PageIcon, pageHref, titleOf } from "@/features/pages";
import { useWorkspace } from "@/features/workspaces";
import { useDebounced } from "@/hooks/use-debounced";
import {
  listRecentPagesOptions,
  searchContentOptions,
  suggestPagesOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { FoundPage, SearchResult } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";

import { useSearchDialog } from "../store";
import { resultsHref } from "../utils/filters";
import { Snippet } from "../utils/snippet";

const itemStyle =
  "flex cursor-default items-center gap-2.5 rounded-md px-2 py-1.5 text-sm data-[selected=true]:bg-accent";
const groupStyle =
  "[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-muted-foreground";

/** Opens with Ctrl+K (⌘K on a Mac) anywhere in a workspace. */
export function SearchDialog() {
  const { isOpen, open, close } = useSearchDialog();

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      if (useSearchDialog.getState().isOpen) close();
      else open();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, close]);

  return (
    <Dialog open={isOpen} onOpenChange={(next) => !next && close()}>
      <DialogContent
        showCloseButton={false}
        className="top-[12vh] translate-y-0 gap-0 overflow-hidden p-0 sm:max-w-xl"
      >
        <DialogTitle className="sr-only">Search</DialogTitle>
        <DialogDescription className="sr-only">
          Find pages by their title or by what they say.
        </DialogDescription>
        {isOpen && <SearchPalette onClose={close} />}
      </DialogContent>
    </Dialog>
  );
}

function SearchPalette({ onClose }: { onClose: () => void }) {
  const workspace = useWorkspace();
  const router = useRouter();
  const [search, setSearch] = useState("");
  const typed = search.trim();
  const fast = useDebounced(typed, 80);
  const slow = useDebounced(typed, 250);

  const recent = useQuery({
    ...listRecentPagesOptions({ path: { workspace_id: workspace.id }, query: { limit: 8 } }),
    enabled: !typed,
    staleTime: 0,
  });
  const titles = useQuery({
    ...suggestPagesOptions({ query: { workspace_id: workspace.id, q: fast } }),
    enabled: fast !== "",
    placeholderData: keepPreviousData,
    // Pages change all the time. Searching again shows what they say now.
    staleTime: 0,
  });
  const content = useQuery({
    ...searchContentOptions({ query: { workspace_id: workspace.id, q: slow, limit: 8 } }),
    enabled: slow !== "",
    placeholderData: keepPreviousData,
    staleTime: 0,
  });

  const go = (href: Route) => {
    onClose();
    router.push(href);
  };
  const seen = new Set((titles.data ?? []).map(({ id }) => id));
  const matches = (content.data ?? []).filter(({ id }) => !seen.has(id));
  // The best result is chosen when results arrive, so that Enter opens it.
  const best = typed ? (titles.data?.[0] ?? matches[0])?.id : recent.data?.data[0]?.id;
  // What the user moved to, as long as the best result stays the same.
  const [chosen, setChosen] = useState<{ best: string | undefined; value: string } | null>(null);
  const selected =
    chosen && chosen.best === best ? chosen.value : (best ?? (typed ? "all-results" : ""));
  const error = titles.error ?? content.error;

  return (
    <Command
      shouldFilter={false}
      label="Search"
      loop
      value={selected}
      onValueChange={(value) => setChosen({ best, value })}
    >
      <div className="flex items-center gap-2 border-b px-4">
        <Search aria-hidden className="size-4.5 shrink-0 text-muted-foreground" />
        <Command.Input
          value={search}
          onValueChange={setSearch}
          placeholder={`Search ${workspace.name}…`}
          className="h-12 w-full bg-transparent text-base outline-none placeholder:text-muted-foreground sm:text-sm"
        />
      </div>
      <Command.List className="max-h-[min(28rem,60vh)] overflow-y-auto p-1.5">
        {error && (
          <p role="alert" className="px-2 py-3 text-sm text-destructive">
            {errorMessage(error)}
          </p>
        )}
        {!typed && (
          <Command.Group heading="Recent" className={groupStyle}>
            {recent.data?.data.map((page) => (
              <Command.Item
                key={page.id}
                value={page.id}
                className={itemStyle}
                onSelect={() => go(pageHref(workspace.id, page.id))}
              >
                <PageIcon icon={page.icon} fileId={page.icon_file_id} kind={page.kind} />
                <span className="truncate">{titleOf(page)}</span>
                <Clock aria-hidden className="ml-auto size-3.5 shrink-0 text-muted-foreground" />
              </Command.Item>
            ))}
            {recent.data?.data.length === 0 && (
              <p className="px-2 py-3 text-sm text-muted-foreground">
                Pages you open will show up here.
              </p>
            )}
          </Command.Group>
        )}
        {typed && (
          <>
            {(titles.data?.length ?? 0) > 0 && (
              <Command.Group heading="Titles" className={groupStyle}>
                {titles.data?.map((page) => (
                  <ResultItem
                    key={page.id}
                    page={page}
                    onSelect={() => go(pageHref(workspace.id, page.id))}
                  />
                ))}
              </Command.Group>
            )}
            {matches.length > 0 && (
              <Command.Group heading="In pages" className={groupStyle}>
                {matches.map((page) => (
                  <ResultItem
                    key={page.id}
                    page={page}
                    snippet={page.snippet}
                    onSelect={() => go(pageHref(page.workspace_id, page.id))}
                  />
                ))}
              </Command.Group>
            )}
            {titles.isSuccess && content.isSuccess && seen.size + matches.length === 0 && (
              <p className="px-2 py-6 text-center text-sm text-muted-foreground">
                Nothing matches “{typed}”. Try fewer words, or look in all workspaces.
              </p>
            )}
            <Command.Item
              value="all-results"
              className={itemStyle}
              onSelect={() => go(resultsHref(workspace.id, typed))}
            >
              <Search aria-hidden className="size-4 shrink-0 text-muted-foreground" />
              <span className="truncate">
                See all results for <span className="font-medium">“{typed}”</span>
              </span>
            </Command.Item>
          </>
        )}
      </Command.List>
      <div className="flex items-center gap-4 border-t px-4 py-2 text-xs text-muted-foreground">
        <span className="flex items-center gap-1">
          <kbd className="font-sans">↑↓</kbd> to choose
        </span>
        <span className="flex items-center gap-1">
          <CornerDownLeft aria-hidden className="size-3" /> to open
        </span>
        <span className="ml-auto">
          <kbd className="font-sans">Esc</kbd> to close
        </span>
      </div>
    </Command>
  );
}

interface ResultItemProps {
  page: FoundPage | SearchResult;
  snippet?: string | null;
  onSelect: () => void;
}

function ResultItem({ page, snippet, onSelect }: ResultItemProps) {
  return (
    <Command.Item value={page.id} className={itemStyle} onSelect={onSelect}>
      <PageIcon icon={page.icon} fileId={page.icon_file_id} kind={page.kind} />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="flex min-w-0 items-baseline gap-2">
          <span className="truncate">{titleOf(page)}</span>
          {page.breadcrumbs.length > 0 && (
            <span className="min-w-0 shrink truncate text-xs text-muted-foreground">
              {page.breadcrumbs.map(titleOf).join(" / ")}
            </span>
          )}
        </span>
        {snippet && (
          <span className="line-clamp-2 text-xs text-muted-foreground">
            <Snippet text={snippet} />
          </span>
        )}
      </span>
    </Command.Item>
  );
}
