"use client";

import { Plus, Table2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { RecentPages, useCreatePage } from "@/features/pages";
import { useSettings } from "@/features/settings";
import { canCreatePages, canInvite, useWorkspace, WorkspaceIcon } from "@/features/workspaces";

export function WorkspaceHome() {
  const workspace = useWorkspace();
  const openSettings = useSettings((state) => state.open);
  const { createPage, isPending } = useCreatePage();

  return (
    <div className="mx-auto max-w-3xl px-6 pt-[8vh] pb-16 sm:px-12">
      <WorkspaceIcon workspace={workspace} className="size-16 text-5xl" />
      <h1 className="mt-4 text-3xl font-bold tracking-tight wrap-break-word">{workspace.name}</h1>
      <p className="mt-3 text-muted-foreground">
        {workspace.is_personal
          ? "Only you can see what is in here."
          : "Everyone in this workspace starts here."}
      </p>
      <div className="mt-6 flex gap-2">
        {canCreatePages(workspace.role) && (
          <Button disabled={isPending} onClick={() => createPage(null)}>
            <Plus />
            New page
          </Button>
        )}
        {canCreatePages(workspace.role) && (
          <Button
            variant="outline"
            disabled={isPending}
            onClick={() => createPage(null, undefined, { kind: "database" })}
          >
            <Table2 />
            New database
          </Button>
        )}
        {canInvite(workspace) && (
          <Button variant="outline" onClick={() => openSettings("members")}>
            Invite people
          </Button>
        )}
      </div>
      <RecentPages />
    </div>
  );
}
