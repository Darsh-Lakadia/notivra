import { dehydrate, HydrationBoundary } from "@tanstack/react-query";
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { requireUser } from "@/features/auth/server";
import { CommentsButton, CommentsPanel } from "@/features/comments";
import { DatabasePage, RowPanel } from "@/features/databases";
import {
  DocumentContent,
  DocumentNotice,
  DocumentSession,
  DocumentTitle,
  PageHistory,
  PeopleHere,
  SaveStatus,
} from "@/features/editor";
import { PageHeader, PageView } from "@/features/pages";
import { getPageDetails } from "@/features/pages/server";
import { ShellHeader } from "@/features/shell";
import { getPageQueryKey } from "@/lib/api/generated/@tanstack/react-query.gen";
import { getQueryClient } from "@/lib/query-client";

export async function generateMetadata({
  params,
}: PageProps<"/w/[workspaceId]/[pageId]">): Promise<Metadata> {
  await requireUser();
  const page = await getPageDetails((await params).pageId);
  return { title: page ? page.title || "Untitled" : "Page not found" };
}

export default async function PagePage({ params }: PageProps<"/w/[workspaceId]/[pageId]">) {
  await requireUser();
  const { workspaceId, pageId } = await params;
  const page = await getPageDetails(pageId);
  if (page?.workspace_id !== workspaceId) notFound();

  // What the hook usePage reads.
  const queryClient = getQueryClient();
  queryClient.setQueryData(getPageQueryKey({ path: { page_id: pageId } }), page);

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <DocumentSession key={pageId} pageId={pageId}>
        <ShellHeader>
          <PageHeader pageId={pageId}>
            <PeopleHere />
            <SaveStatus />
            <CommentsButton pageId={pageId} />
            <PageHistory pageId={pageId} />
          </PageHeader>
        </ShellHeader>
        <DocumentNotice />
        <div className="flex min-h-0 flex-1">
          <main className="min-w-0 flex-1 overflow-y-auto">
            <PageView pageId={pageId} title={<DocumentTitle pageId={pageId} />}>
              {page.kind === "database" ? (
                <DatabasePage pageId={pageId} />
              ) : (
                <>
                  {page.kind === "row" && <RowPanel pageId={pageId} />}
                  <DocumentContent pageId={pageId} />
                </>
              )}
            </PageView>
          </main>
          <CommentsPanel pageId={pageId} />
        </div>
      </DocumentSession>
    </HydrationBoundary>
  );
}
