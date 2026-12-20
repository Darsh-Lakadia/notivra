"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import {
  acceptInvitationMutation,
  declineInvitationMutation,
  listReceivedInvitationsOptions,
  listReceivedInvitationsQueryKey,
  listWorkspacesQueryKey,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { ReceivedInvitationResponse } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";
import { toastError } from "@/lib/toast-error";

import { ROLES } from "../utils/permissions";

import { WorkspaceIcon } from "./workspace-icon";

export function ReceivedInvitations({ email }: { email: string }) {
  const invitations = useQuery(listReceivedInvitationsOptions());

  if (invitations.isPending) return <Skeleton className="h-20" />;
  if (!invitations.data) return <FieldError>{errorMessage(invitations.error)}</FieldError>;
  if (invitations.data.data.length === 0) {
    return (
      <p className="text-pretty text-muted-foreground">
        There are no open invitations for <strong className="text-foreground">{email}</strong>. If
        you were invited at another address, log in with that one.
      </p>
    );
  }
  return (
    <ul className="divide-y rounded-lg border">
      {invitations.data.data.map((invitation) => (
        <Invitation key={invitation.id} invitation={invitation} />
      ))}
    </ul>
  );
}

function Invitation({ invitation }: { invitation: ReceivedInvitationResponse }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const reload = () =>
    queryClient.invalidateQueries({ queryKey: listReceivedInvitationsQueryKey() });
  const accept = useMutation({
    ...acceptInvitationMutation(),
    onSuccess: async ({ id }) => {
      await queryClient.invalidateQueries({ queryKey: listWorkspacesQueryKey() });
      router.push(`/w/${id}`);
      await reload();
    },
    onError: toastError,
  });
  const decline = useMutation({
    ...declineInvitationMutation(),
    onSuccess: reload,
    onError: toastError,
  });
  const { workspace, inviter } = invitation;
  const role = `as ${ROLES[invitation.role].label.toLowerCase()}`;
  const pending = accept.isPending || accept.isSuccess || decline.isPending;
  const path = { invitation_id: invitation.id };

  return (
    <li className="flex flex-wrap items-center gap-3 p-4">
      <WorkspaceIcon workspace={workspace} className="size-8 text-xl" />
      <div className="min-w-40 flex-1">
        <p className="font-medium wrap-break-word">{workspace.name}</p>
        <p className="text-sm text-muted-foreground">
          {inviter ? `${inviter.display_name} invited you ${role}` : `Invited ${role}`}
        </p>
      </div>
      <div className="flex gap-2">
        <Button variant="outline" disabled={pending} onClick={() => decline.mutate({ path })}>
          Decline
        </Button>
        <Button disabled={pending} onClick={() => accept.mutate({ path })}>
          Join
        </Button>
      </div>
    </li>
  );
}
