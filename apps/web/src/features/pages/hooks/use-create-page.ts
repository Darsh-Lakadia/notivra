"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useCallback } from "react";

import { useWorkspace } from "@/features/workspaces";
import { createPageMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { toastError } from "@/lib/toast-error";

import { placePage } from "../cache";
import { useExpanded } from "../store";
import { pageHref } from "../utils/page";

interface CreateOptions {
  kind?: "page" | "database";
  /** False for a database that appears inside the current page. */
  open?: boolean;
}

/** Adds an empty page and opens it. The function stays the same between renders. */
export function useCreatePage() {
  const { id: workspaceId } = useWorkspace();
  const queryClient = useQueryClient();
  const router = useRouter();
  const expand = useExpanded((state) => state.expand);
  const { mutate, isPending } = useMutation({
    ...createPageMutation(),
    onSuccess: (page) => {
      placePage(queryClient, workspaceId, page, { parentId: page.parent_id, afterId: undefined });
      if (page.parent_id) expand([page.parent_id]);
    },
    onError: toastError,
  });

  const createPage = useCallback(
    /** `onCreated` runs while the current page is still open. */
    (
      parentId: string | null,
      onCreated?: (pageId: string) => void,
      { kind = "page", open = true }: CreateOptions = {},
    ) => {
      const id = crypto.randomUUID();
      mutate(
        { body: { id, workspace_id: workspaceId, parent_id: parentId, kind } },
        {
          onSuccess: () => {
            onCreated?.(id);
            if (open) router.push(pageHref(workspaceId, id));
          },
        },
      );
    },
    [mutate, workspaceId, router],
  );
  return { isPending, createPage };
}
