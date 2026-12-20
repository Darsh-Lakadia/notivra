import type { Route } from "next";

import type { AccessLevel } from "@/lib/api/generated/types.gen";

export const pageHref = (workspaceId: string, pageId: string) =>
  `/w/${workspaceId}/${pageId}` as Route;

export const titleOf = ({ title }: { title: string }) => title || "Untitled";

// These decide what to show. The API checks every request again.

export const canEdit = (access: AccessLevel) => access === "can_edit" || access === "full_access";

export const canManage = (access: AccessLevel) => access === "full_access";
