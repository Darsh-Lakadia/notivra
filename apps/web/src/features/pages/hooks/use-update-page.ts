"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { useWorkspace } from "@/features/workspaces";
import { updatePageMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { toastError } from "@/lib/toast-error";

import { patchPage, refreshPages } from "../cache";

/** Changes the title or icon. They show up everywhere before the server has answered. */
export function useUpdatePage(pageId: string) {
  const { id: workspaceId } = useWorkspace();
  const queryClient = useQueryClient();

  return useMutation({
    ...updatePageMutation(),
    // In order, so that the latest title wins.
    scope: { id: `updatePage,${pageId}` },
    onMutate: ({ body: { title, icon } }) =>
      patchPage(queryClient, workspaceId, pageId, {
        ...(typeof title === "string" && { title }),
        ...(icon !== undefined && { icon }),
      }),
    onError: async (error) => {
      toastError(error);
      await refreshPages(queryClient, workspaceId);
    },
  });
}
