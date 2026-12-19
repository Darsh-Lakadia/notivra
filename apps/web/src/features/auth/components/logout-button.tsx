"use client";

import { useMutation } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { logoutMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { errorMessage } from "@/lib/api/problem";

export function LogoutButton() {
  const logOut = useMutation({
    ...logoutMutation(),
    // A full page load, so that nothing of this user's data stays in memory.
    onSuccess: () => window.location.replace("/login"),
  });

  return (
    <div className="flex items-center gap-3">
      {logOut.isError && (
        <p role="alert" className="text-sm text-destructive">
          {errorMessage(logOut.error)}
        </p>
      )}
      <Button
        variant="outline"
        disabled={logOut.isPending || logOut.isSuccess}
        onClick={() => logOut.mutate({})}
      >
        Log out
      </Button>
    </div>
  );
}
