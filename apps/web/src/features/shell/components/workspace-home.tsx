"use client";

import { Button } from "@/components/ui/button";
import { useSettings } from "@/features/settings";
import { canInvite, useWorkspace, WorkspaceIcon } from "@/features/workspaces";

export function WorkspaceHome() {
  const workspace = useWorkspace();
  const openSettings = useSettings((state) => state.open);

  return (
    <div className="mx-auto max-w-3xl px-6 pt-[8vh] pb-16 sm:px-12">
      <WorkspaceIcon workspace={workspace} className="size-16 text-5xl" />
      <h1 className="mt-4 text-3xl font-bold tracking-tight wrap-break-word">{workspace.name}</h1>
      <p className="mt-3 text-muted-foreground">
        {workspace.is_personal
          ? "Only you can see what is in here. It has no pages yet."
          : "Everyone in this workspace starts here. It has no pages yet."}
      </p>
      {canInvite(workspace) && (
        <Button variant="outline" className="mt-6" onClick={() => openSettings("members")}>
          Invite people
        </Button>
      )}
    </div>
  );
}
