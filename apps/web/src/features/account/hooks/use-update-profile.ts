"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import {
  getCurrentUserQueryKey,
  updateCurrentUserMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";

export function useUpdateProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    ...updateCurrentUserMutation(),
    // One after another. The answer to one change would not contain another that is being saved.
    scope: { id: "updateProfile" },
    onSuccess: (user) => queryClient.setQueryData(getCurrentUserQueryKey(), user),
  });
}
