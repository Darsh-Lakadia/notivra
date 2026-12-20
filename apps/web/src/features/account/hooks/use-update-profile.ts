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
    onSuccess: (user) => queryClient.setQueryData(getCurrentUserQueryKey(), user),
  });
}
