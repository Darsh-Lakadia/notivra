import type { Route } from "next";

import type { AccessLevel } from "@/lib/api/generated/types.gen";

export const pageHref = (workspaceId: string, pageId: string) =>
  `/w/${workspaceId}/${pageId}` as Route;

export const titleOf = ({ title }: { title: string }) => title || "Untitled";

// These decide what to show. The API checks every request again.

export const canEdit = (access: AccessLevel) => access === "can_edit" || access === "full_access";

/** Whether the content and the look of a page can be changed now. */
export const isEditable = (page: {
  access: AccessLevel;
  deleted_at: string | null;
  is_locked: boolean;
}) => canEdit(page.access) && !page.deleted_at && !page.is_locked;

export const canManage = (access: AccessLevel) => access === "full_access";
