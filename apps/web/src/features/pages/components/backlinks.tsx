"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { useWorkspace } from "@/features/workspaces";
import { listBacklinksOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import { cn } from "@/lib/utils";

import { pageHref, titleOf } from "../utils/page";

import { PageIcon } from "./page-icon";

/** The pages that link to or mention this one. Shown only when there are some. */
export function Backlinks({ pageId }: { pageId: string }) {
  const { id: workspaceId } = useWorkspace();
  const [open, setOpen] = useState(false);
  const { data } = useQuery({
    ...listBacklinksOptions({ path: { page_id: pageId } }),
    // Links are found a moment after somebody writes them.
    staleTime: 30_000,
  });
  if (!data?.length) return null;

  return (
    <div className="mb-2 text-sm">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="-ml-1.5 flex h-7 items-center gap-1 rounded-md px-1.5 text-muted-foreground outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
      >
        <ArrowUpRight aria-hidden className="size-4" />
        {data.length} {data.length === 1 ? "backlink" : "backlinks"}
        <ChevronRight
          aria-hidden
          className={cn("size-3.5 transition-transform", open && "rotate-90")}
        />
      </button>
      {open && (
        <ul aria-label="Linked from" className="mt-1 flex flex-col border-l pl-2">
          {data.map((page) => (
            <li key={page.id}>
              <Link
                href={pageHref(workspaceId, page.id)}
                className="flex h-7 items-center gap-2 rounded-md px-1.5 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
              >
                <PageIcon icon={page.icon} fileId={page.icon_file_id} kind={page.kind} />
                <span className="truncate underline decoration-border underline-offset-4">
                  {titleOf(page)}
                </span>
                {page.breadcrumbs.length > 0 && (
                  <span className="truncate text-xs text-muted-foreground">
                    {page.breadcrumbs.map(titleOf).join(" / ")}
                  </span>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
