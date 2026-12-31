"use client";

import { useQuery } from "@tanstack/react-query";

import { getFileOptions } from "@/lib/api/generated/@tanstack/react-query.gen";

const INTERVAL = 3000;

/** What the API knows about a file. Asks again while somebody else is uploading it. */
export function useFile(fileId: string | null, { enabled }: { enabled: boolean }) {
  return useQuery({
    ...getFileOptions({ path: { file_id: fileId ?? "" } }),
    enabled: enabled && fileId !== null,
    refetchInterval: ({ state }) => (state.data?.content_type === null ? INTERVAL : false),
  });
}
