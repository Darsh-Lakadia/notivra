"use client";

import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { SettingGroup } from "@/components/shared/setting";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { useFormatDate } from "@/features/auth";
import {
  listInvitationsInfiniteOptions,
  listInvitationsInfiniteQueryKey,
  listMembersInfiniteOptions,
  withdrawInvitationMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { errorMessage } from "@/lib/api/problem";
import { toastError } from "@/lib/toast-error";

import { useWorkspace } from "../hooks/use-workspace";
import { canInvite, ROLES } from "../utils/permissions";

import { CreateWorkspaceDialog } from "./create-workspace-dialog";
import { InviteForm } from "./invite-form";
import { MemberRow } from "./member-row";

export function MemberSettings() {
  const workspace = useWorkspace();

  if (workspace.is_personal) return <PersonalWorkspaceNotice />;
  return (
    <>
      {canInvite(workspace) && (
        <div className="mb-9">
          <InviteForm />
        </div>
      )}
      <MemberList />
      {canInvite(workspace) && <InvitationList />}
    </>
  );
}

function PersonalWorkspaceNotice() {
  const [creating, setCreating] = useState(false);

  return (
    <div className="flex flex-col items-start gap-4">
      <p className="text-sm text-pretty text-muted-foreground">
        Your personal workspace is only for you. Create another one to work with other people.
      </p>
      <Button onClick={() => setCreating(true)}>Create a workspace</Button>
      <CreateWorkspaceDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}

function MemberList() {
  const { id } = useWorkspace();
  const path = { workspace_id: id };
  const members = useInfiniteQuery({
    ...listMembersInfiniteOptions({ path }),
    initialPageParam: { path },
    getNextPageParam: (page) => page.next_cursor,
  });

  return (
    <SettingGroup title="Members">
      {members.isPending && <Skeleton className="h-12" />}
      {members.isError && !members.data && <FieldError>{errorMessage(members.error)}</FieldError>}
      {members.data && (
        <ul className="flex flex-col gap-1">
          {members.data.pages.flatMap((page) =>
            page.data.map((member) => <MemberRow key={member.user.id} member={member} />),
          )}
        </ul>
      )}
      <LoadMore query={members} />
    </SettingGroup>
  );
}

function InvitationList() {
  const { id } = useWorkspace();
  const path = { workspace_id: id };
  const queryClient = useQueryClient();
  const formatDate = useFormatDate({ dateStyle: "medium" });
  const invitations = useInfiniteQuery({
    ...listInvitationsInfiniteOptions({ path }),
    initialPageParam: { path },
    getNextPageParam: (page) => page.next_cursor,
  });
  const withdraw = useMutation({
    ...withdrawInvitationMutation(),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: listInvitationsInfiniteQueryKey({ path }) }),
    onError: toastError,
  });
  const open = invitations.data?.pages.flatMap((page) => page.data) ?? [];

  if (invitations.isError && !invitations.data) {
    return <FieldError>{errorMessage(invitations.error)}</FieldError>;
  }
  if (open.length === 0) return null;
  return (
    <SettingGroup title="Open invitations">
      <ul className="flex flex-col gap-1">
        {open.map((invitation) => (
          <li key={invitation.id} className="flex items-center gap-3 py-2">
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm">{invitation.email}</p>
              <p className="text-[0.8125rem] text-muted-foreground">
                {ROLES[invitation.role].label}, valid until {formatDate(invitation.expires_at)}
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              aria-label={`Withdraw invitation to ${invitation.email}`}
              disabled={withdraw.isPending}
              onClick={() => withdraw.mutate({ path: { ...path, invitation_id: invitation.id } })}
            >
              Withdraw
            </Button>
          </li>
        ))}
      </ul>
      <LoadMore query={invitations} />
    </SettingGroup>
  );
}

interface LoadMoreProps {
  query: { hasNextPage: boolean; isFetchingNextPage: boolean; fetchNextPage: () => unknown };
}

function LoadMore({ query }: LoadMoreProps) {
  if (!query.hasNextPage) return null;
  return (
    <Button
      variant="ghost"
      className="self-start"
      disabled={query.isFetchingNextPage}
      onClick={() => query.fetchNextPage()}
    >
      Show more
    </Button>
  );
}
