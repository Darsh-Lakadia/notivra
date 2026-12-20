"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, SmilePlus } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useEffect } from "react";

import { EmojiPicker } from "@/components/shared/emoji-picker";
import { Button } from "@/components/ui/button";
import { useWorkspace } from "@/features/workspaces";
import { listRecentPagesQueryKey } from "@/lib/api/generated/@tanstack/react-query.gen";
import { visitPage } from "@/lib/api/generated/sdk.gen";
import type { PageResponse } from "@/lib/api/generated/types.gen";

import { useCreatePage } from "../hooks/use-create-page";
import { usePage } from "../hooks/use-page";
import { usePageActions } from "../hooks/use-page-actions";
import { usePageTitle } from "../hooks/use-page-title";
import { useUpdatePage } from "../hooks/use-update-page";
import { levelOptions } from "../queries";
import { canEdit, canManage, pageHref, titleOf } from "../utils/page";

import { DeleteForever } from "./hidden-pages";
import { PageIcon } from "./page-icon";

export function PageView({ pageId }: { pageId: string }) {
  const page = usePage(pageId);
  const editable = canEdit(page.access) && !page.deleted_at;
  useRecordVisit(page);

  return (
    <>
      <HiddenNotice page={page} />
      <div className="group/page mx-auto max-w-3xl px-6 pt-[8vh] pb-32 sm:px-12">
        <Icon page={page} editable={editable} />
        {editable ? (
          <TitleInput page={page} />
        ) : (
          <h1 className="text-4xl leading-tight font-bold wrap-break-word">{titleOf(page)}</h1>
        )}
        <PagesInside page={page} editable={editable} />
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

function TitleInput({ page }: { page: PageResponse }) {
  const { title, change, save } = usePageTitle(page.id, page.title);

  return (
    <h1>
      <textarea
        rows={1}
        aria-label="Title"
        placeholder="Untitled"
        maxLength={2000}
        // A page without a title is most likely new.
        autoFocus={page.title === ""}
        value={title}
        onChange={(event) => change(event.target.value)}
        onBlur={save}
        onKeyDown={(event) => {
          if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
          event.preventDefault();
          event.currentTarget.blur();
        }}
        className="block field-sizing-content w-full resize-none bg-transparent text-4xl leading-tight font-bold outline-none placeholder:text-muted-foreground/50"
      />
    </h1>
  );
}

function PagesInside({ page, editable }: { page: PageResponse; editable: boolean }) {
  const { data: pages } = useQuery({
    ...levelOptions(page.workspace_id, page.id),
    enabled: !page.deleted_at,
  });
  const { createPage, isPending } = useCreatePage();

  return (
    <div className="mt-6">
      {pages && pages.length > 0 && (
        <ul aria-label="Pages inside">
          {pages.map((child) => (
            <li key={child.id}>
              <Link
                href={pageHref(page.workspace_id, child.id)}
                className="-mx-1.5 flex items-center gap-2 rounded-md px-1.5 py-1 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
              >
                <PageIcon icon={child.icon} className="text-lg" />
                <span className="truncate font-medium underline decoration-foreground/20 underline-offset-4">
                  {titleOf(child)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {editable && (
        <Button
          variant="ghost"
          className="mt-1 -ml-2.5 text-muted-foreground"
          disabled={isPending}
          onClick={() => createPage(page.id)}
        >
          <Plus />
          Add a page inside
        </Button>
      )}
    </div>
  );
}
