"use client";

import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";

import { logoutMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { errorMessage } from "@/lib/api/problem";

export function useLogout() {
  return useMutation({
    ...logoutMutation(),
    // A full page load, so that nothing of this user's data stays in memory.
    onSuccess: () => window.location.replace("/login"),
    onError: (error) => toast.error(errorMessage(error)),
  });
}
