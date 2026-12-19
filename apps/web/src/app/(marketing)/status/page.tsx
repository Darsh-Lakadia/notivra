import { dehydrate, HydrationBoundary } from "@tanstack/react-query";
import type { Metadata } from "next";
import { connection } from "next/server";

import { SystemStatus } from "@/features/system-status";
import { getReadinessOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import { getQueryClient } from "@/lib/query-client";

export const metadata: Metadata = { title: "System status" };

export default async function StatusPage() {
  await connection();
  const queryClient = getQueryClient();
  // Never throws: when the API is down, the browser retries and shows the failure.
  await queryClient.prefetchQuery(getReadinessOptions());

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <h1 className="text-3xl font-semibold tracking-tight">System status</h1>
      <SystemStatus />
    </HydrationBoundary>
  );
}
