"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ImagePlus, Lock, SmilePlus } from "lucide-react";
import { type ReactNode, useEffect } from "react";

import { EmojiPicker } from "@/components/shared/emoji-picker";
import { Button } from "@/components/ui/button";
import { useWorkspace } from "@/features/workspaces";
import { listRecentPagesQueryKey } from "@/lib/api/generated/@tanstack/react-query.gen";
import { visitPage } from "@/lib/api/generated/sdk.gen";
import type { PageResponse } from "@/lib/api/generated/types.gen";
import { cn } from "@/lib/utils";

import { usePage } from "../hooks/use-page";
import { usePageActions } from "../hooks/use-page-actions";
import { useUpdatePage } from "../hooks/use-update-page";
import { useUploadImage } from "../hooks/use-upload-image";
import { canEdit, canManage, isEditable, titleOf } from "../utils/page";

import { Backlinks } from "./backlinks";
import { DeleteForever } from "./hidden-pages";
import { PageCover, randomPreset } from "./page-cover";
import { PageIcon } from "./page-icon";

interface PageViewProps {
  pageId: string;
  title: ReactNode;
  /** The content. */
  children: ReactNode;
}

export function PageView({ pageId, title, children }: PageViewProps) {
  const page = usePage(pageId);
  const editable = isEditable(page);
  const { mutate } = useUpdatePage(page.id);
  const hasIcon = Boolean(page.icon ?? page.icon_file_id);
  useRecordVisit(page);

  return (
    <div className="group/page">
      <HiddenNotice page={page} />
      <PageCover page={page} editable={editable} />
      <div
        className={cn(
          "mx-auto px-6 pb-32 sm:px-12",
          // A database needs the room for its columns.
          page.full_width || page.kind === "database" ? "max-w-none sm:px-24" : "max-w-3xl",
          page.cover ? "pt-6" : "pt-[8vh]",
        )}
      >
        <div className={cn(page.cover && hasIcon && "-mt-16")}>
          <Icon page={page} editable={editable} />
        </div>
        {editable && (
          <div className="flex gap-1">
            {!hasIcon && <AddIcon page={page} />}
            {!page.cover && (
              <Button
                variant="ghost"
                className={HIDDEN_BUTTON}
                onClick={() =>
                  mutate({
                    path: { page_id: page.id },
                    body: { cover: { preset: randomPreset(), file_id: null, position: 50 } },
                  })
                }
              >
                <ImagePlus />
                Add cover
              </Button>
            )}
          </div>
        )}
        {page.is_locked && !page.deleted_at && <LockedNotice page={page} />}
        {title}
        <Backlinks pageId={page.id} />
        {children}
      </div>
    </div>
  );
}

// Visible when the pointer is over the page, as in a notebook that keeps its tools aside.
const HIDDEN_BUTTON =
  "mb-1 -ml-2.5 text-muted-foreground opacity-0 group-hover/page:opacity-100 focus-visible:opacity-100 aria-expanded:opacity-100 pointer-coarse:opacity-100";

function LockedNotice({ page }: { page: PageResponse }) {
  const { mutate } = useUpdatePage(page.id);
  return (
    <p className="mb-2 flex items-center gap-1.5 text-sm text-muted-foreground">
      <Lock className="size-3.5" />
      This page is locked, so that nothing changes by accident.
      {canEdit(page.access) && (
        <Button
          variant="link"
          size="sm"
          className="h-auto p-0"
          onClick={() => mutate({ path: { page_id: page.id }, body: { is_locked: false } })}
        >
          Unlock
        </Button>
      )}
    </p>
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

/** Emoji or uploaded image. */
function useIconPicker(page: PageResponse) {
  const { mutate } = useUpdatePage(page.id);
  const { upload, preview } = useUploadImage(page.id);
  const body = (icon: string | null) => ({ path: { page_id: page.id }, body: { icon } });
  return {
    preview,
    onSelect: (icon: string) => mutate(body(icon)),
    onRemove: () => mutate(body(null)),
    onUpload: () =>
      void upload().then(
        (fileId) =>
          fileId && mutate({ path: { page_id: page.id }, body: { icon_file_id: fileId } }),
      ),
  };
}

const BIG_ICON = "mb-3 size-20 text-7xl";

function Icon({ page, editable }: { page: PageResponse; editable: boolean }) {
  const { preview, onSelect, onRemove, onUpload } = useIconPicker(page);
  const hasIcon = Boolean(page.icon ?? page.icon_file_id);

  if (preview) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={preview} alt="" className={cn(BIG_ICON, "rounded-lg object-cover")} />;
  }
  if (!hasIcon) return null;
  const icon = <PageIcon icon={page.icon} fileId={page.icon_file_id} className={BIG_ICON} />;
  if (!editable) return icon;
  return (
    <EmojiPicker onSelect={onSelect} onRemove={onRemove} onUpload={onUpload}>
      <button
        type="button"
        aria-label="Change icon"
        className="relative -ml-1 block rounded-lg outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
      >
        {icon}
      </button>
    </EmojiPicker>
  );
}

function AddIcon({ page }: { page: PageResponse }) {
  const { onSelect, onUpload } = useIconPicker(page);
  return (
    <EmojiPicker onSelect={onSelect} onUpload={onUpload}>
      <Button variant="ghost" className={HIDDEN_BUTTON}>
        <SmilePlus />
        Add icon
      </Button>
    </EmojiPicker>
  );
}
