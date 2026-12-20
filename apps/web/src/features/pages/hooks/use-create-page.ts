"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { useWorkspace } from "@/features/workspaces";
import { createPageMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { toastError } from "@/lib/toast-error";

import { placePage } from "../cache";
import { useExpanded } from "../store";
import { pageHref } from "../utils/page";

/** Adds an empty page and opens it. */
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
      router.push(pageHref(workspaceId, page.id));
    },
    onError: toastError,
  });

  return {
    isPending,
    createPage: (parentId: string | null) =>
      mutate({
        body: { id: crypto.randomUUID(), workspace_id: workspaceId, parent_id: parentId },
      }),
  };
}
