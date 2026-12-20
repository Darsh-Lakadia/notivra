import "server-only";

import { cache } from "react";

import { listWorkspaces } from "@/lib/api/generated/sdk.gen";
import type { CursorPageWorkspaceResponse } from "@/lib/api/generated/types.gen";
import { asVisitor } from "@/lib/api/session.server";

/** The visitor's workspaces, the last used one first. */
export const getWorkspaces = cache(async (): Promise<CursorPageWorkspaceResponse> => {
  const { data, error } = await listWorkspaces(await asVisitor());
  if (data) return data;
  throw new Error("The workspaces could not be loaded.", { cause: error });
});
