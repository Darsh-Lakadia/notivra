import type { InviteRequest, Role, WorkspaceResponse } from "@/lib/api/generated/types.gen";

// These decide what to show. The API checks every request again.

export const ROLES: Record<Role, { label: string; description: string }> = {
  owner: { label: "Owner", description: "Can do everything, including deleting the workspace" },
  admin: { label: "Admin", description: "Can change settings and manage members" },
  member: { label: "Member", description: "Can create and edit pages" },
  guest: { label: "Guest", description: "Sees only the pages shared with them" },
};

export const isManager = (role: Role) => role === "owner" || role === "admin";

export const canSeeMembers = (role: Role) => role !== "guest";

/** At the top of the workspace. Guests can add pages only inside pages shared with them. */
export const canCreatePages = (role: Role) => role !== "guest";

export function canInvite({ role, is_personal, members_can_invite }: WorkspaceResponse): boolean {
  if (is_personal) return false;
  return isManager(role) || (role === "member" && members_can_invite);
}

/** Nobody can hand out more than they have. */
export const invitableRoles = (role: Role): InviteRequest["role"][] =>
  isManager(role) ? ["member", "admin", "guest"] : ["member", "guest"];
