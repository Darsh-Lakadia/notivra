"use client";

import { useSuspenseQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";

import { getWorkspaceOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { WorkspaceResponse } from "@/lib/api/generated/types.gen";

/** The open workspace. Its layout puts it in the cache before anything renders. */
export function useWorkspace(): WorkspaceResponse {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  return useSuspenseQuery(getWorkspaceOptions({ path: { workspace_id: workspaceId } })).data;
}
