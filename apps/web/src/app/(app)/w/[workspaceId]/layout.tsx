import { dehydrate, HydrationBoundary } from "@tanstack/react-query";
import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";

import { requireUser } from "@/features/auth/server";
import { UnsavedPages } from "@/features/editor";
import { favoritesKey, levelKey } from "@/features/pages";
import { getSidebarPages } from "@/features/pages/server";
import { AppShell, SIDEBAR_COOKIE } from "@/features/shell";
import { getWorkspaces } from "@/features/workspaces/server";
import {
  getCurrentUserQueryKey,
  getWorkspaceQueryKey,
  listWorkspacesQueryKey,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { getQueryClient } from "@/lib/query-client";

async function findWorkspace(workspaceId: string) {
  return (await getWorkspaces()).data.find(({ id }) => id === workspaceId);
}

export async function generateMetadata({
  params,
}: LayoutProps<"/w/[workspaceId]">): Promise<Metadata> {
  await requireUser();
  const workspace = await findWorkspace((await params).workspaceId);
  return { title: workspace?.name ?? "Page not found" };
}

export default async function WorkspaceLayout({
  children,
  params,
}: LayoutProps<"/w/[workspaceId]">) {
  const user = await requireUser();
  const workspace = (await findWorkspace((await params).workspaceId)) ?? notFound();

  const { topLevel, favorites } = await getSidebarPages(workspace.id);

  // What the hooks useCurrentUser and useWorkspace and the sidebar read.
  const queryClient = getQueryClient();
  queryClient.setQueryData(getCurrentUserQueryKey(), user);
  queryClient.setQueryData(listWorkspacesQueryKey(), await getWorkspaces());
  queryClient.setQueryData(
    getWorkspaceQueryKey({ path: { workspace_id: workspace.id } }),
    workspace,
  );
  queryClient.setQueryData(levelKey(workspace.id, null), topLevel);
  queryClient.setQueryData(favoritesKey(workspace.id), favorites);
  const sidebarOpen = (await cookies()).get(SIDEBAR_COOKIE)?.value !== "closed";

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <AppShell initialSidebarOpen={sidebarOpen}>
        <UnsavedPages />
        {children}
      </AppShell>
    </HydrationBoundary>
  );
}
