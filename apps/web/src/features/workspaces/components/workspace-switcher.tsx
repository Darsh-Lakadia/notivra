"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, ChevronDown, LogOut, Mail, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useCurrentUser, useLogout } from "@/features/auth";
import {
  listReceivedInvitationsOptions,
  listWorkspacesOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";

import { useWorkspace } from "../hooks/use-workspace";

import { CreateWorkspaceDialog } from "./create-workspace-dialog";
import { WorkspaceIcon } from "./workspace-icon";

export function WorkspaceSwitcher() {
  const current = useWorkspace();
  const user = useCurrentUser();
  const workspaces = useQuery(listWorkspacesOptions());
  const invitations = useQuery(listReceivedInvitationsOptions());
  const [creating, setCreating] = useState(false);
  const logOut = useLogout();
  const invitationCount = invitations.data?.data.length ?? 0;

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger className="flex h-8 min-w-0 flex-1 items-center gap-2 rounded-md px-2 text-sm font-medium text-sidebar-accent-foreground outline-none hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring aria-expanded:bg-sidebar-accent">
          <WorkspaceIcon workspace={current} />
          <span className="truncate">{current.name}</span>
          <ChevronDown aria-hidden className="size-3.5 shrink-0 text-muted-foreground" />
          {invitationCount > 0 && (
            <span className="ml-auto size-2 shrink-0 rounded-full bg-primary">
              <span className="sr-only">You have invitations</span>
            </span>
          )}
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-72">
          <DropdownMenuLabel className="truncate font-normal">{user.email}</DropdownMenuLabel>
          {workspaces.data?.data.map((workspace) => (
            <DropdownMenuItem key={workspace.id} asChild>
              <Link
                href={`/w/${workspace.id}`}
                aria-current={workspace.id === current.id ? "true" : undefined}
              >
                <WorkspaceIcon workspace={workspace} />
                <span className="truncate">{workspace.name}</span>
                {workspace.id === current.id && <Check aria-hidden className="ml-auto" />}
              </Link>
            </DropdownMenuItem>
          ))}
          <DropdownMenuItem onSelect={() => setCreating(true)}>
            <Plus aria-hidden className="mx-0.5" />
            New workspace
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          {invitationCount > 0 && (
            <DropdownMenuItem asChild>
              <Link href="/invitations">
                <Mail aria-hidden className="mx-0.5" />
                Invitations
                <span className="ml-auto rounded-full bg-primary px-1.5 text-xs text-primary-foreground!">
                  {invitationCount}
                </span>
              </Link>
            </DropdownMenuItem>
          )}
          <DropdownMenuItem disabled={logOut.isPending} onSelect={() => logOut.mutate({})}>
            <LogOut aria-hidden className="mx-0.5" />
            Log out
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <CreateWorkspaceDialog open={creating} onOpenChange={setCreating} />
    </>
  );
}
