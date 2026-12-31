"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { Command } from "cmdk";
import { PanelTop } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { canCreatePages, useWorkspace } from "@/features/workspaces";
import { useDebounced } from "@/hooks/use-debounced";
import { listMoveTargetsOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import { movePage } from "@/lib/api/generated/sdk.gen";
import { errorMessage } from "@/lib/api/problem";
import { toastError } from "@/lib/toast-error";

import { refreshPages } from "../cache";
import { titleOf } from "../utils/page";

import { PageIcon } from "./page-icon";

interface MoveDialogProps {
  page: { id: string; title: string; parent_id: string | null };
  onClose: () => void;
}

const itemStyle =
  "flex h-9 cursor-default items-center gap-2 rounded-md px-2 text-sm data-[selected=true]:bg-accent";

export function MoveDialog({ page, onClose }: MoveDialogProps) {
  const workspace = useWorkspace();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const q = useDebounced(search.trim());
  const targets = useQuery({
    ...listMoveTargetsOptions({ path: { page_id: page.id }, query: { q } }),
    placeholderData: keepPreviousData,
    // Pages change while the dialog is closed.
    staleTime: 0,
  });

  const moveTo = async (parentId: string | null, name: string) => {
    onClose();
    const { error } = await movePage({
      path: { page_id: page.id },
      body: { parent_id: parentId },
    });
    if (error) return toastError(error);
    toast(`Moved to ${name}`);
    await refreshPages(queryClient, workspace.id);
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent showCloseButton={false} className="top-[15vh] translate-y-0 p-0 sm:max-w-lg">
        <DialogTitle className="sr-only">Move {titleOf(page)}</DialogTitle>
        <DialogDescription className="sr-only">
          Choose the page that it should go into.
        </DialogDescription>
        <Command shouldFilter={false} label="Pages">
          <Command.Input
            value={search}
            onValueChange={setSearch}
            placeholder={`Move ${titleOf(page)} to…`}
            className="h-12 w-full border-b bg-transparent px-4 text-base outline-none placeholder:text-muted-foreground sm:text-sm"
          />
          <Command.List className="max-h-80 overflow-y-auto p-1.5">
            {targets.isError && (
              <p role="alert" className="px-2 py-3 text-sm text-destructive">
                {errorMessage(targets.error)}
              </p>
            )}
            {targets.isSuccess && (
              <Command.Empty className="px-2 py-3 text-sm text-muted-foreground">
                No page with this title
              </Command.Empty>
            )}
            {page.parent_id !== null && !q && canCreatePages(workspace.role) && (
              <Command.Item
                value="top"
                className={itemStyle}
                onSelect={() => moveTo(null, workspace.name)}
              >
                <PanelTop aria-hidden className="mx-0.5 size-4 text-muted-foreground" />
                Top of {workspace.name}
              </Command.Item>
            )}
            {targets.data
              ?.filter(({ id }) => id !== page.parent_id)
              .map((target) => (
                <Command.Item
                  key={target.id}
                  value={target.id}
                  className={itemStyle}
                  onSelect={() => moveTo(target.id, titleOf(target))}
                >
                  <PageIcon icon={target.icon} fileId={target.icon_file_id} kind={target.kind} />
                  <span className="truncate">{titleOf(target)}</span>
                  <span className="max-w-2/5 shrink-0 truncate text-[0.8125rem] text-muted-foreground">
                    {target.breadcrumbs.map(titleOf).join(" / ")}
                  </span>
                </Command.Item>
              ))}
          </Command.List>
        </Command>
      </DialogContent>
    </Dialog>
  );
}
