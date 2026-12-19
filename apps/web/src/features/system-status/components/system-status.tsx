"use client";

import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { getReadinessOptions } from "@/lib/api/generated/@tanstack/react-query.gen";

const MESSAGES = {
  pending: "Checking…",
  success: "All systems are working.",
  error: "Some systems are unavailable. Please try again in a moment.",
};

export function SystemStatus() {
  const { status, isFetching, refetch } = useQuery({ ...getReadinessOptions(), retry: false });

  return (
    <div className="mt-6 flex flex-wrap items-center gap-4">
      <p role="status">{MESSAGES[status]}</p>
      <Button variant="outline" disabled={isFetching} onClick={() => refetch()}>
        Check again
      </Button>
    </div>
  );
}
