"use client";

import "../editor.css";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { EditorContent, useEditor } from "@tiptap/react";
import { History } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { isEditable, usePage } from "@/features/pages";
import {
  getPageQueryKey,
  getRevisionOptions,
  listRevisionsInfiniteOptions,
  listRevisionsInfiniteQueryKey,
  restoreRevisionMutation,
  saveRevisionMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { RevisionResponse, RevisionSummary } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";
import { toastError } from "@/lib/toast-error";
import { cn } from "@/lib/utils";

import { schemaExtensions } from "../extensions";

const time = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

/** The button in the page's header, and the window with earlier versions. */
export function PageHistory({ pageId }: { pageId: string }) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Tooltip>
        <TooltipTrigger asChild>
          <DialogTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label="Page history">
              <History />
            </Button>
          </DialogTrigger>
        </TooltipTrigger>
        <TooltipContent>Page history</TooltipContent>
      </Tooltip>
      <DialogContent className="flex h-[min(44rem,85vh)] flex-col gap-0 p-0 sm:max-w-5xl">
        {open && <HistoryBrowser pageId={pageId} onDone={() => setOpen(false)} />}
      </DialogContent>
    </Dialog>
  );
}

function HistoryBrowser({ pageId, onDone }: { pageId: string; onDone: () => void }) {
  const page = usePage(pageId);
  const editable = isEditable(page);
  const queryClient = useQueryClient();
  const options = { path: { page_id: pageId } };
  const list = useInfiniteQuery({
    ...listRevisionsInfiniteOptions(options),
    initialPageParam: options,
    getNextPageParam: (part: { next_cursor?: string | null }) => part.next_cursor,
    staleTime: 0,
  });
  const versions = list.data?.pages.flatMap((part) => part.data) ?? [];
  const [chosenId, setChosenId] = useState<string | null>(null);
  const selectedId = chosenId ?? versions[0]?.id ?? null;
  const selected = useQuery({
    ...getRevisionOptions({ path: { revision_id: selectedId ?? "" } }),
    enabled: selectedId !== null,
  });

  const restore = useMutation({
    ...restoreRevisionMutation(),
    onSuccess: async () => {
      toast.success("Version restored");
      onDone();
      await queryClient.invalidateQueries({ queryKey: getPageQueryKey(options) });
    },
    onError: toastError,
  });

  return (
    <>
      <div className="flex items-center border-b px-4 py-3">
        <DialogTitle>Page history</DialogTitle>
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-1 md:grid-cols-[1fr_18rem]">
        <div className="min-h-0 overflow-y-auto border-b md:border-r md:border-b-0">
          {selected.data ? (
            <Preview revision={selected.data} />
          ) : selected.isError ? (
            <p role="alert" className="p-6 text-destructive">
              {errorMessage(selected.error)}
            </p>
          ) : list.data && versions.length === 0 ? (
            <p className="p-6 text-muted-foreground">
              No earlier versions yet. They are kept automatically while you write.
            </p>
          ) : (
            <div className="space-y-3 p-8">
              <Skeleton className="h-8 w-1/2" />
              <Skeleton className="h-4" />
              <Skeleton className="h-4 w-4/5" />
            </div>
          )}
        </div>
        <div className="flex min-h-0 flex-col">
          {editable && <SaveVersion pageId={pageId} onSaved={setChosenId} />}
          <ul aria-label="Versions" className="min-h-0 flex-1 overflow-y-auto p-1.5">
            {versions.map((version) => (
              <li key={version.id}>
                <VersionRow
                  version={version}
                  isSelected={version.id === selectedId}
                  onSelect={() => setChosenId(version.id)}
                />
              </li>
            ))}
            {list.hasNextPage && (
              <li>
                <Button
                  variant="ghost"
                  size="sm"
                  className="w-full"
                  disabled={list.isFetchingNextPage}
                  onClick={() => void list.fetchNextPage()}
                >
                  Show older versions
                </Button>
              </li>
            )}
          </ul>
          {editable && (
            <div className="border-t p-3">
              <Button
                className="w-full"
                disabled={!selected.data || restore.isPending}
                onClick={() => selectedId && restore.mutate({ path: { revision_id: selectedId } })}
              >
                Restore this version
              </Button>
              <p className="mt-2 text-xs text-muted-foreground">
                The page as it is now is kept as a version too.
              </p>
            </div>
          )}
        </div>
      </div>
    </>
  );
}

function VersionRow({
  version,
  isSelected,
  onSelect,
}: {
  version: RevisionSummary;
  isSelected: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      aria-current={isSelected}
      onClick={onSelect}
      className={cn(
        "flex w-full flex-col rounded-md px-2.5 py-2 text-left text-sm outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring",
        isSelected && "bg-accent",
      )}
    >
      <span className="font-medium">
        {version.name ?? time.format(new Date(version.created_at))}
      </span>
      <span className="text-xs text-muted-foreground">
        {version.name && `${time.format(new Date(version.created_at))} · `}
        {version.author?.display_name ?? "Unknown"}
      </span>
    </button>
  );
}

/** The content of a version, as the page showed it. */
function Preview({ revision }: { revision: RevisionResponse }) {
  const editor = useEditor(
    {
      extensions: schemaExtensions,
      content: revision.content,
      editable: false,
      immediatelyRender: true,
      editorProps: { attributes: { class: "document", "aria-label": "Version content" } },
    },
    [revision.id],
  );
  return (
    <div className="mx-auto max-w-3xl px-8 py-8">
      <h1 className="mb-4 text-3xl font-semibold">{revision.title || "Untitled"}</h1>
      <EditorContent editor={editor} />
    </div>
  );
}

function SaveVersion({ pageId, onSaved }: { pageId: string; onSaved: (id: string) => void }) {
  const [name, setName] = useState("");
  const queryClient = useQueryClient();
  const save = useMutation({
    ...saveRevisionMutation(),
    onSuccess: async (revision) => {
      setName("");
      toast.success("Version saved");
      onSaved(revision.id);
      await queryClient.invalidateQueries({
        queryKey: listRevisionsInfiniteQueryKey({ path: { page_id: pageId } }),
      });
    },
    onError: toastError,
  });
  return (
    <form
      className="flex gap-2 border-b p-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim()) save.mutate({ path: { page_id: pageId }, body: { name: name.trim() } });
      }}
    >
      <Input
        aria-label="Version name"
        placeholder="Name this version"
        maxLength={100}
        value={name}
        onChange={(event) => setName(event.target.value)}
      />
      <Button type="submit" variant="outline" disabled={!name.trim() || save.isPending}>
        Save
      </Button>
    </form>
  );
}
