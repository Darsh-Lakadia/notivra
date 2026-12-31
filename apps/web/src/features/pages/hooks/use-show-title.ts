"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import { useWorkspace } from "@/features/workspaces";

import { patchPage } from "../cache";

/** Shows a title that is being typed everywhere. The editor saves it. */
export function useShowTitle(pageId: string) {
  const { id: workspaceId } = useWorkspace();
  const queryClient = useQueryClient();
  return useCallback(
    (title: string) => patchPage(queryClient, workspaceId, pageId, { title }),
    [queryClient, workspaceId, pageId],
  );
}
