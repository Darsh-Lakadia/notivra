"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { useWorkspace } from "@/features/workspaces";
import { updatePageMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { toastError } from "@/lib/toast-error";

import { patchPage, refreshPages } from "../cache";

/** Changes how a page looks. It shows everywhere before the server has answered. */
export function useUpdatePage(pageId: string) {
  const { id: workspaceId } = useWorkspace();
  const queryClient = useQueryClient();

  return useMutation({
    ...updatePageMutation(),
    // In order, so that the latest title wins.
    scope: { id: `updatePage,${pageId}` },
    onMutate: ({ body }) => {
      const { title, icon, icon_file_id, cover, full_width, is_locked } = body;
      patchPage(queryClient, workspaceId, pageId, {
        ...(typeof title === "string" && { title }),
        // Choosing one kind of icon removes the other.
        ...(icon !== undefined && { icon, icon_file_id: null }),
        ...(icon_file_id !== undefined && { icon_file_id, icon: null }),
        ...(cover !== undefined && {
          cover: cover && {
            preset: cover.preset ?? null,
            file_id: cover.file_id ?? null,
            position: cover.position ?? 50,
          },
        }),
        ...(typeof full_width === "boolean" && { full_width }),
        ...(typeof is_locked === "boolean" && { is_locked }),
      });
    },
    onError: async (error) => {
      toastError(error);
      await refreshPages(queryClient, workspaceId);
    },
  });
}
