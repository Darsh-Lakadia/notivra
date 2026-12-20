"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { SmilePlus } from "lucide-react";
import { type ReactNode, useEffect } from "react";

import { EmojiPicker } from "@/components/shared/emoji-picker";
import { Button } from "@/components/ui/button";
import { useWorkspace } from "@/features/workspaces";
import { listRecentPagesQueryKey } from "@/lib/api/generated/@tanstack/react-query.gen";
import { visitPage } from "@/lib/api/generated/sdk.gen";
import type { PageResponse } from "@/lib/api/generated/types.gen";

import { usePage } from "../hooks/use-page";
import { usePageActions } from "../hooks/use-page-actions";
import { useUpdatePage } from "../hooks/use-update-page";
import { canEdit, canManage, titleOf } from "../utils/page";

import { DeleteForever } from "./hidden-pages";
import { PageIcon } from "./page-icon";

interface PageViewProps {
  pageId: string;
  title: ReactNode;
  /** The content. */
  children: ReactNode;
}

export function PageView({ pageId, title, children }: PageViewProps) {
  const page = usePage(pageId);
  const editable = canEdit(page.access) && !page.deleted_at;
  useRecordVisit(page);

  return (
    <>
      <HiddenNotice page={page} />
      <div className="group/page mx-auto max-w-3xl px-6 pt-[8vh] pb-32 sm:px-12">
        <Icon page={page} editable={editable} />
        {title}
        {children}
      </div>
    </>
  );
}

/** Tells the API, so that the page appears in the list of recent pages. */
function useRecordVisit({ id, title, deleted_at }: PageResponse) {
  const queryClient = useQueryClient();
  const { id: workspaceId } = useWorkspace();
  // A failure here does not affect the user.
  const { mutate } = useMutation({
    mutationFn: (pageId: string) => visitPage({ path: { page_id: pageId } }),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: listRecentPagesQueryKey({ path: { workspace_id: workspaceId } }),
      }),
  });

  useEffect(() => {
    if (!deleted_at) mutate(id);
  }, [id, deleted_at, mutate]);

  useEffect(() => {
    document.title = titleOf({ title });
  }, [title]);
}

function HiddenNotice({ page }: { page: PageResponse }) {
  const { restore, deleteForever, unarchive } = usePageActions(page.id);

  if (page.deleted_at) {
    return (
      <Notice text="This page is in the trash.">
        {canEdit(page.access) && (
          <Button variant="outline" size="sm" onClick={restore}>
            Restore
          </Button>
        )}
        {canManage(page.access) && (
          <DeleteForever title={titleOf(page)} onConfirm={deleteForever}>
            <Button variant="destructive" size="sm">
              Delete for good
            </Button>
          </DeleteForever>
        )}
      </Notice>
    );
  }
  if (!page.archived_at) return null;
  return (
    <Notice text="This page is archived.">
      {canEdit(page.access) && (
        <Button variant="outline" size="sm" onClick={unarchive}>
          Unarchive
        </Button>
      )}
    </Notice>
  );
}

function Notice({ text, children }: { text: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-2 bg-muted px-4 py-2 text-sm">
      <p>{text}</p>
      {children}
    </div>
  );
}

function Icon({ page, editable }: { page: PageResponse; editable: boolean }) {
  const { mutate } = useUpdatePage(page.id);
  const change = (icon: string | null) => mutate({ path: { page_id: page.id }, body: { icon } });

  if (!editable) {
    return page.icon && <PageIcon icon={page.icon} className="mb-3 size-20 text-7xl" />;
  }
  return (
    <EmojiPicker onSelect={change} onRemove={page.icon ? () => change(null) : undefined}>
      {page.icon ? (
        <button
          type="button"
          aria-label="Change icon"
          className="mb-3 -ml-1 grid size-20 place-items-center rounded-lg text-7xl leading-none outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
        >
          {page.icon}
        </button>
      ) : (
        <Button
          variant="ghost"
          className="mb-1 -ml-2.5 text-muted-foreground opacity-0 group-hover/page:opacity-100 focus-visible:opacity-100 aria-expanded:opacity-100 pointer-coarse:opacity-100"
        >
          <SmilePlus />
          Add icon
        </Button>
      )}
    </EmojiPicker>
  );
}
