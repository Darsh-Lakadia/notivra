"use client";

import { useQuery } from "@tanstack/react-query";

import { getFileOptions } from "@/lib/api/generated/@tanstack/react-query.gen";

const INTERVAL = 3000;
// A preview is usually ready in seconds. One that is not ready after a minute will not be.
const PREVIEW_CHECKS = 20;

interface UseFileOptions {
  enabled: boolean;
  /** Ask again until the preview is ready. */
  waitForPreview?: boolean;
}

/** What the API knows about a file. Asks again while somebody else is uploading it. */
export function useFile(fileId: string | null, { enabled, waitForPreview }: UseFileOptions) {
  return useQuery({
    ...getFileOptions({ path: { file_id: fileId ?? "" } }),
    enabled: enabled && fileId !== null,
    refetchInterval: ({ state }) => {
      if (state.data?.content_type === null) return INTERVAL;
      const waiting = waitForPreview && state.data && !state.data.has_preview;
      return waiting && state.dataUpdateCount < PREVIEW_CHECKS ? INTERVAL : false;
    },
  });
}
