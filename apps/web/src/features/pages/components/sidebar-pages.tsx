"use client";

import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useRef } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { canCreatePages, useWorkspace } from "@/features/workspaces";
import { errorMessage } from "@/lib/api/problem";

import { useCreatePage } from "../hooks/use-create-page";
import { levelOptions } from "../queries";

import { Favorites } from "./favorites";
import { PageTree } from "./page-tree";
import { SharedPages } from "./shared-pages";
import { SidebarHeading } from "./sidebar-heading";

interface SidebarPagesProps {
  /** Called when the user opened a page. */
  onNavigate?: (() => void) | undefined;
}

/** The part of the sidebar with the user's favorites and all pages. It scrolls by itself. */
export function SidebarPages({ onNavigate }: SidebarPagesProps) {
  const workspace = useWorkspace();
  const topLevel = useQuery(levelOptions(workspace.id, null));
  const { createPage, isPending } = useCreatePage();
  const scrollRef = useRef<HTMLDivElement>(null);
  const addPage = () => {
    onNavigate?.();
    createPage(null);
  };

  return (
    <div ref={scrollRef} className="relative min-h-0 flex-1 overflow-y-auto px-2 pt-4 pb-2">
      {/* One element, because the tree watches the size of what is above it. */}
      <div>
        <Favorites onNavigate={onNavigate} />
        <SharedPages onNavigate={onNavigate} />
        <SidebarHeading
          action={
            canCreatePages(workspace.role) && (
              <Button
                variant="ghost"
                size="icon-sm"
                className="size-6 text-muted-foreground"
                aria-label="Add a page"
                disabled={isPending}
                onClick={addPage}
              >
                <Plus />
              </Button>
            )
          }
        >
          Pages
        </SidebarHeading>
      </div>
      {topLevel.isPending && <Skeleton className="mx-1 my-1 h-6" />}
      {topLevel.isError && !topLevel.data && (
        <p role="alert" className="px-2 py-1 text-[0.8125rem] text-destructive">
          {errorMessage(topLevel.error)}
        </p>
      )}
      {topLevel.data?.length === 0 && (
        <p className="px-2 py-1 text-[0.8125rem] text-muted-foreground">
          {workspace.role === "guest" ? "Pages shared with you appear here." : "No pages yet"}
        </p>
      )}
      {topLevel.data && topLevel.data.length > 0 && (
        <PageTree scrollRef={scrollRef} onNavigate={onNavigate} />
      )}
    </div>
  );
}
