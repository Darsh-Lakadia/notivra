"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { Skeleton } from "@/components/ui/skeleton";
import { useWorkspace } from "@/features/workspaces";
import { listRecentPagesOptions } from "@/lib/api/generated/@tanstack/react-query.gen";

import { pageHref, titleOf } from "../utils/page";
import { timeAgo } from "../utils/time-ago";

import { PageIcon } from "./page-icon";

const COUNT = 10;

/** The pages that the user opened last. Nothing while there are none. */
export function RecentPages() {
  const { id: workspaceId } = useWorkspace();
  const { data, isPending, dataUpdatedAt } = useQuery(
    listRecentPagesOptions({ path: { workspace_id: workspaceId }, query: { limit: COUNT } }),
  );

  if (isPending) return <Skeleton className="mt-10 h-24" />;
  if (!data?.data.length) return null;
  return (
    <section aria-labelledby="recent-pages" className="mt-10">
      <h2 id="recent-pages" className="mb-1.5 text-sm font-medium text-muted-foreground">
        Recently opened
      </h2>
      <ul className="-mx-2">
        {data.data.map((page) => (
          <li key={page.id}>
            <Link
              href={pageHref(workspaceId, page.id)}
              className="flex h-9 items-center gap-2 rounded-md px-2 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
            >
              <PageIcon icon={page.icon} fileId={page.icon_file_id} kind={page.kind} />
              <span className="truncate text-sm font-medium">{titleOf(page)}</span>
              <span className="ml-auto shrink-0 text-[0.8125rem] text-muted-foreground">
                {timeAgo(page.visited_at, dataUpdatedAt)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
