"use client";

import { useMutation, useQuery } from "@tanstack/react-query";

import { SettingGroup } from "@/components/shared/setting";
import { Button } from "@/components/ui/button";
import { FieldError } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { useFormatDate } from "@/features/auth";
import {
  listWorkspacesOptions,
  restoreWorkspaceMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import type { WorkspaceResponse } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";
import { toastError } from "@/lib/toast-error";

import { WorkspaceIcon } from "./workspace-icon";

export function DeletedWorkspaces() {
  const deleted = useQuery(listWorkspacesOptions({ query: { deleted: true } }));
  const workspaces = deleted.data?.data;

  return (
    <SettingGroup title="Deleted workspaces">
      {deleted.isPending && <Skeleton className="h-12" />}
      {deleted.isError && !workspaces && <FieldError>{errorMessage(deleted.error)}</FieldError>}
      {workspaces?.length === 0 && (
        <p className="text-sm text-muted-foreground">
          Workspaces you delete stay here for 30 days, so you can restore them.
        </p>
      )}
      {workspaces && workspaces.length > 0 && (
        <ul className="flex flex-col gap-1">
          {workspaces.map((workspace) => (
            <DeletedWorkspace key={workspace.id} workspace={workspace} />
          ))}
        </ul>
      )}
    </SettingGroup>
  );
}

function DeletedWorkspace({ workspace }: { workspace: WorkspaceResponse }) {
  const formatDate = useFormatDate({ dateStyle: "medium" });
  const restore = useMutation({
    ...restoreWorkspaceMutation(),
    onSuccess: ({ id }) => window.location.replace(`/w/${id}`),
    onError: toastError,
  });

  return (
    <li className="flex items-center gap-3 py-2">
      <WorkspaceIcon workspace={workspace} className="size-6" />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm">{workspace.name}</p>
        {workspace.deleted_at && (
          <p className="text-[0.8125rem] text-muted-foreground">
            Deleted {formatDate(workspace.deleted_at)}
          </p>
        )}
      </div>
      <Button
        variant="outline"
        size="sm"
        aria-label={`Restore ${workspace.name}`}
        disabled={restore.isPending}
        onClick={() => restore.mutate({ path: { workspace_id: workspace.id } })}
      >
        Restore
      </Button>
    </li>
  );
}
