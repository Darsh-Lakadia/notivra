"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { useWorkspace } from "@/features/workspaces";
import { movePage } from "@/lib/api/generated/sdk.gen";
import type { PageNode } from "@/lib/api/generated/types.gen";
import { toastError } from "@/lib/toast-error";

import { placePage, refreshPages } from "../cache";
import { pageListsKey } from "../queries";
import type { Place } from "../utils/tree";

interface Move {
  page: PageNode;
  place: Place;
}

/** Moves a page in the tree at once, and back if the server refuses. */
export function useMovePage() {
  const { id: workspaceId } = useWorkspace();
  const queryClient = useQueryClient();
  const mutationKey = ["movePage", workspaceId];

  return useMutation({
    mutationKey,
    // One after another, because each move depends on where the one before left things.
    scope: { id: mutationKey.join() },
    mutationFn: ({ page, place }: Move) =>
      movePage({
        path: { page_id: page.id },
        body: {
          parent_id: place.parentId,
          ...(place.afterId !== undefined && { after_id: place.afterId }),
        },
        throwOnError: true,
      }),
    onMutate: async ({ page, place }) => {
      const queryKey = pageListsKey(workspaceId);
      // A list that is on its way would bring back the old order.
      await queryClient.cancelQueries({ queryKey });
      const before = queryClient.getQueriesData<PageNode[]>({ queryKey });
      placePage(queryClient, workspaceId, page, place);
      return before;
    },
    onError: (error, _move, before) => {
      before?.forEach(([queryKey, pages]) => queryClient.setQueryData(queryKey, pages));
      toastError(error);
    },
    onSettled: () => {
      // While more moves are waiting, the server's order is out of date.
      if (queryClient.isMutating({ mutationKey }) > 1) return;
      return refreshPages(queryClient, workspaceId);
    },
  });
}
