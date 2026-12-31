"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import {
  getCurrentUserQueryKey,
  logoutMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { CurrentUser } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";
import { deleteLocalDocuments } from "@/lib/local-documents";

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    ...logoutMutation(),
    onSuccess: async () => {
      const user = queryClient.getQueryData<CurrentUser>(getCurrentUserQueryKey());
      if (user) await deleteLocalDocuments(user.id);
      // A full page load, so that nothing of this user's data stays in memory.
      window.location.replace("/login");
    },
    onError: (error) => toast.error(errorMessage(error)),
  });
}
