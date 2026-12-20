"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import {
  getWorkspaceQueryKey,
  listWorkspacesQueryKey,
  updateWorkspaceMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";

export function useUpdateWorkspace() {
  const queryClient = useQueryClient();
  return useMutation({
    ...updateWorkspaceMutation(),
    // One after another. The answer to one change would not contain another that is being saved.
    scope: { id: "updateWorkspace" },
    onSuccess: (workspace, { path }) => {
      queryClient.setQueryData(getWorkspaceQueryKey({ path }), workspace);
      return queryClient.invalidateQueries({ queryKey: listWorkspacesQueryKey() });
    },
  });
}
