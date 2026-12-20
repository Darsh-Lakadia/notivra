"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { PersonAvatar } from "@/components/shared/person-avatar";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useCurrentUser } from "@/features/auth";
import {
  getWorkspaceQueryKey,
  listMembersInfiniteQueryKey,
  removeMemberMutation,
  updateMemberMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { MemberResponse, Role } from "@/lib/api/generated/types.gen";
import { toastError } from "@/lib/toast-error";

import { useWorkspace } from "../hooks/use-workspace";
import { invitableRoles, isManager, ROLES } from "../utils/permissions";

export function MemberRow({ member }: { member: MemberResponse }) {
  const me = useCurrentUser();
  const workspace = useWorkspace();
  const { user, role } = member;
  // Leaving is in the general settings.
  const editable = isManager(workspace.role) && role !== "owner" && user.id !== me.id;

  return (
    <li className="flex items-center gap-3 py-2">
      <PersonAvatar person={user} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm">
          {user.display_name}
          {user.id === me.id && <span className="text-muted-foreground"> (you)</span>}
        </p>
        <p className="truncate text-[0.8125rem] text-muted-foreground">{user.email}</p>
      </div>
      {editable ? (
        <RoleMenu member={member} />
      ) : (
        <span className="px-2.5 text-sm text-muted-foreground">{ROLES[role].label}</span>
      )}
    </li>
  );
}

function RoleMenu({ member: { user, role } }: { member: MemberResponse }) {
  const workspace = useWorkspace();
  const queryClient = useQueryClient();
  const [asking, setAsking] = useState<"remove" | "transfer" | null>(null);
  const workspacePath = { workspace_id: workspace.id };
  const path = { ...workspacePath, user_id: user.id };

  const callbacks = {
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({
          queryKey: listMembersInfiniteQueryKey({ path: workspacePath }),
        }),
        // A transfer changes the user's own role as well.
        queryClient.invalidateQueries({ queryKey: getWorkspaceQueryKey({ path: workspacePath }) }),
      ]),
    onError: toastError,
  };
  const update = useMutation({ ...updateMemberMutation(), ...callbacks });
  const remove = useMutation({ ...removeMemberMutation(), ...callbacks });
  const setRole = (next: Role) => update.mutate({ path, body: { role: next } });

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            disabled={update.isPending || remove.isPending}
            aria-label={`Role of ${user.display_name}: ${ROLES[role].label}`}
          >
            {ROLES[role].label}
            <ChevronDown aria-hidden className="text-muted-foreground" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-72">
          {invitableRoles(workspace.role).map((option) => (
            <DropdownMenuItem key={option} onSelect={() => option !== role && setRole(option)}>
              <div className="flex-1">
                <p>{ROLES[option].label}</p>
                <p className="text-xs text-muted-foreground!">{ROLES[option].description}</p>
              </div>
              {option === role && <Check aria-label="Current role" />}
            </DropdownMenuItem>
          ))}
          <DropdownMenuSeparator />
          {workspace.role === "owner" && role !== "guest" && (
            <DropdownMenuItem onSelect={() => setAsking("transfer")}>Make owner</DropdownMenuItem>
          )}
          <DropdownMenuItem variant="destructive" onSelect={() => setAsking("remove")}>
            Remove from workspace
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {asking === "transfer" && (
        <ConfirmDialog
          title={`Make ${user.display_name} the owner?`}
          description="You become an admin. Only the new owner can give the workspace back."
          action="Make owner"
          onConfirm={() => setRole("owner")}
          onClose={() => setAsking(null)}
        />
      )}
      {asking === "remove" && (
        <ConfirmDialog
          title={`Remove ${user.display_name}?`}
          description="They lose access to this workspace right away."
          action="Remove"
          onConfirm={() => remove.mutate({ path })}
          onClose={() => setAsking(null)}
        />
      )}
    </>
  );
}
