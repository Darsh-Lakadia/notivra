"use client";

import { keepPreviousData, useInfiniteQuery } from "@tanstack/react-query";
import { Trash2, Undo2 } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useState } from "react";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { LoadMore } from "@/components/shared/load-more";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import { useWorkspace } from "@/features/workspaces";
import { useDebounced } from "@/hooks/use-debounced";
import {
  listArchiveInfiniteOptions,
  listTrashInfiniteOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { HiddenPage } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";

import { usePageActions } from "../hooks/use-page-actions";
import { canEdit, canManage, pageHref, titleOf } from "../utils/page";
import { timeAgo } from "../utils/time-ago";

import { PageIcon } from "./page-icon";

type Kind = "trash" | "archive";

const TEXT = {
  trash: {
    label: "Trash",
    search: "Search the trash",
    empty: "The trash is empty.",
    hidden: "Deleted",
    restore: "Restore",
    note: "Pages are deleted for good after 30 days in the trash.",
  },
  archive: {
    label: "Archive",
    search: "Search the archive",
    empty: "Nothing is archived.",
    hidden: "Archived",
    restore: "Unarchive",
    note: "Archived pages leave the sidebar. They can still be opened and edited.",
  },
} as const;

interface HiddenPagesProps {
  kind: Kind;
  /** The button that opens the list. */
  children: ReactNode;
  onNavigate?: (() => void) | undefined;
}

export function HiddenPages({ kind, children, onNavigate }: HiddenPagesProps) {
  const [open, setOpen] = useState(false);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent
        side="right"
        align="end"
        collisionPadding={8}
        aria-label={TEXT[kind].label}
        className="w-[min(26rem,calc(100vw-1rem))] gap-0 p-0"
      >
        <HiddenPageList
          kind={kind}
          onNavigate={() => {
            setOpen(false);
            onNavigate?.();
          }}
        />
      </PopoverContent>
    </Popover>
  );
}

function HiddenPageList({ kind, onNavigate }: { kind: Kind; onNavigate: () => void }) {
  const { id } = useWorkspace();
  const [search, setSearch] = useState("");
  const q = useDebounced(search.trim());
  const text = TEXT[kind];
  const options = { path: { workspace_id: id }, query: { q } };
  const common = {
    initialPageParam: options,
    getNextPageParam: (page: { next_cursor?: string | null }) => page.next_cursor,
    placeholderData: keepPreviousData,
    staleTime: 0,
  };
  const trash = useInfiniteQuery({
    ...listTrashInfiniteOptions(options),
    ...common,
    enabled: kind === "trash",
  });
  const archive = useInfiniteQuery({
    ...listArchiveInfiniteOptions(options),
    ...common,
    enabled: kind === "archive",
  });
  const list = kind === "trash" ? trash : archive;
  const pages = list.data?.pages.flatMap((part) => part.data);

  return (
    <>
      <div className="p-2.5">
        <Input
          type="search"
          aria-label={text.search}
          placeholder={text.search}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </div>
      <div className="flex max-h-[min(22rem,50vh)] min-h-24 flex-col overflow-y-auto px-1.5">
        {list.isPending && <Skeleton className="mx-1 h-9" />}
        {list.isError && !pages && (
          <p role="alert" className="px-1.5 py-2 text-destructive">
            {errorMessage(list.error)}
          </p>
        )}
        {pages?.length === 0 && (
          <p className="px-1.5 py-2 text-muted-foreground">
            {q ? "No page with this title" : text.empty}
          </p>
        )}
        {pages && pages.length > 0 && (
          <ul>
            {pages.map((page) => (
              <HiddenPageRow
                key={page.id}
                kind={kind}
                page={page}
                now={list.dataUpdatedAt}
                onNavigate={onNavigate}
              />
            ))}
          </ul>
        )}
        <LoadMore query={list} />
      </div>
      <p className="mt-1.5 border-t px-3 py-2 text-xs text-muted-foreground">{text.note}</p>
    </>
  );
}

interface HiddenPageRowProps {
  kind: Kind;
  page: HiddenPage;
  now: number;
  onNavigate: () => void;
}

function HiddenPageRow({ kind, page, now, onNavigate }: HiddenPageRowProps) {
  const { id: workspaceId } = useWorkspace();
  const actions = usePageActions(page.id);
  const text = TEXT[kind];
  const title = titleOf(page);

  return (
    <li className="flex items-center gap-1 rounded-md pr-1 hover:bg-accent">
      <Link
        href={pageHref(workspaceId, page.id)}
        className="flex min-w-0 flex-1 items-center gap-2 rounded-md px-1.5 py-1 outline-none focus-visible:ring-2 focus-visible:ring-ring"
        onClick={onNavigate}
      >
        <PageIcon icon={page.icon} fileId={page.icon_file_id} kind={page.kind} />
        <span className="min-w-0">
          <span className="block truncate">{title}</span>
          <span className="block text-xs text-muted-foreground">
            {text.hidden} {timeAgo(page.hidden_at, now)}
          </span>
        </span>
      </Link>
      {canEdit(page.access) && (
        <Button
          variant="ghost"
          size="icon-sm"
          title={text.restore}
          aria-label={`${text.restore} ${title}`}
          onClick={kind === "trash" ? actions.restore : actions.unarchive}
        >
          <Undo2 />
        </Button>
      )}
      {kind === "trash" && canManage(page.access) && (
        <DeleteForever title={title} onConfirm={actions.deleteForever}>
          <Button
            variant="ghost"
            size="icon-sm"
            title="Delete for good"
            aria-label={`Delete ${title} for good`}
          >
            <Trash2 />
          </Button>
        </DeleteForever>
      )}
    </li>
  );
}

interface DeleteForeverProps {
  title: string;
  onConfirm: () => void;
  children: ReactNode;
}

export function DeleteForever({ title, onConfirm, children }: DeleteForeverProps) {
  return (
    <ConfirmDialog
      title={`Delete ${title} for good?`}
      description="The page and all pages in it are deleted. This cannot be undone."
      action="Delete for good"
      onConfirm={onConfirm}
    >
      {children}
    </ConfirmDialog>
  );
}
