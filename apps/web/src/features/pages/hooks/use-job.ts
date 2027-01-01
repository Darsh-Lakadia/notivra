"use client";

import { useQuery } from "@tanstack/react-query";

import { getJobOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { JobResponse } from "@/lib/api/generated/types.gen";

const POLL_EVERY = 1500;

export const isFinished = (job: JobResponse) => job.status === "done" || job.status === "failed";

/** An export or import, asked for again until it is finished. */
export function useJob(jobId: string | null) {
  return useQuery({
    ...getJobOptions({ path: { job_id: jobId ?? "" } }),
    enabled: jobId !== null,
    refetchInterval: (query) =>
      query.state.data && isFinished(query.state.data) ? false : POLL_EVERY,
  });
}

export const downloadJobUrl = (jobId: string) => `/api/v1/jobs/${jobId}/download`;
