"use client";

import { useDraggable, useDroppable } from "@dnd-kit/core";
import { ChevronRight, Plus } from "lucide-react";
import Link from "next/link";
import type { ComponentProps } from "react";

import { Button } from "@/components/ui/button";
import { useWorkspace } from "@/features/workspaces";
import type { PageNode } from "@/lib/api/generated/types.gen";
import { cn } from "@/lib/utils";

import { canEdit, pageHref, titleOf } from "../utils/page";
import type { Zone } from "../utils/tree";

import { PageIcon } from "./page-icon";
import { PageMenu } from "./page-menu";

export const ROW_HEIGHT = 30;
const INDENT = 14;
/** Deeper pages are not indented further, so that their titles stay readable. */
const MAX_INDENTED = 12;

interface PageRowProps extends ComponentProps<"div"> {
  page: PageNode;
  isCurrent: boolean;
  draggable: boolean;
  /** Where something that is being dragged would go. */
  dropZone: Zone | null;
  menuOpen: boolean;
  onMenuOpenChange: (open: boolean) => void;
  onNavigate: (() => void) | undefined;
  depth?: number;
  expanded?: boolean;
  /** Left out where pages cannot be expanded. */
  onToggle?: () => void;
  onPrepareToggle?: () => void;
  onAddPage?: () => void;
}

/** One page in the sidebar. The list around it handles the keyboard. */
export function PageRow({
  page,
  isCurrent,
  draggable,
  dropZone,
  menuOpen,
  onMenuOpenChange,
  onNavigate,
  depth = 0,
  expanded = false,
  onToggle,
  onPrepareToggle,
  onAddPage,
  className,
  ...props
}: PageRowProps) {
  const { id: workspaceId } = useWorkspace();
  const drag = useDraggable({ id: page.id, disabled: !draggable });
  const drop = useDroppable({ id: page.id });
  const title = titleOf(page);
  const left = 4 + Math.min(depth, MAX_INDENTED) * INDENT;

  return (
    <div
      ref={(element) => {
        drag.setNodeRef(element);
        drop.setNodeRef(element);
      }}
      className={cn(
        "group/row flex items-center rounded-md pr-1 text-sm font-medium select-none hover:bg-sidebar-accent has-[[aria-expanded=true]]:bg-sidebar-accent",
        isCurrent && "bg-sidebar-accent text-sidebar-accent-foreground",
        drag.isDragging && "opacity-40",
        dropZone === "inside" && "bg-primary/15 hover:bg-primary/15",
        className,
      )}
      onContextMenu={(event) => {
        event.preventDefault();
        onMenuOpenChange(true);
      }}
      {...props}
      {...drag.listeners}
    >
      <span className="shrink-0" style={{ width: left }} />
      {onToggle && (
        <span className="size-5 shrink-0">
          {page.has_children && (
            <button
              type="button"
              tabIndex={-1}
              aria-label={expanded ? `Collapse ${title}` : `Expand ${title}`}
              className="grid size-5 place-items-center rounded-sm text-muted-foreground hover:bg-foreground/10"
              onPointerEnter={onPrepareToggle}
              onClick={onToggle}
            >
              <ChevronRight
                aria-hidden
                className={cn("size-3.5 transition-transform", expanded && "rotate-90")}
              />
            </button>
          )}
        </span>
      )}
      <Link
        href={pageHref(workspaceId, page.id)}
        draggable={false}
        tabIndex={onToggle ? -1 : undefined}
        aria-current={isCurrent ? "page" : undefined}
        className={cn(
          "flex h-full min-w-0 flex-1 items-center gap-1.5 rounded-sm pl-1 outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring",
          // Otherwise dropping a page where it was would open it.
          drag.isDragging && "pointer-events-none",
        )}
        {...(onNavigate && { onClick: onNavigate })}
      >
        <PageIcon icon={page.icon} fileId={page.icon_file_id} kind={page.kind} />
        <span className="truncate">{title}</span>
      </Link>
      <span className="flex w-0 shrink-0 overflow-hidden group-hover/row:w-auto group-has-[[aria-expanded=true]]/row:w-auto focus-within:w-auto pointer-coarse:w-auto">
        <PageMenu
          page={page}
          tabIndex={onToggle ? -1 : 0}
          className="size-6 text-muted-foreground"
          open={menuOpen}
          onOpenChange={onMenuOpenChange}
        />
        {onAddPage && canEdit(page.access) && (
          <Button
            variant="ghost"
            size="icon-sm"
            tabIndex={-1}
            className="size-6 text-muted-foreground"
            aria-label={`Add a page in ${title}`}
            onClick={onAddPage}
          >
            <Plus />
          </Button>
        )}
      </span>
      {(dropZone === "before" || dropZone === "after") && (
        <span
          className={cn(
            "pointer-events-none absolute right-1 h-0.5 rounded-full bg-primary",
            dropZone === "before" ? "-top-px" : "-bottom-px",
          )}
          style={{ left: left + (expanded && dropZone === "after" ? INDENT : 0) }}
        />
      )}
    </div>
  );
}

/** What follows the pointer while a page is dragged. */
export function DraggedPage({ page }: { page: PageNode }) {
  return (
    <div className="flex h-7.5 w-fit max-w-60 items-center gap-1.5 rounded-md bg-popover px-2 text-sm font-medium shadow-md ring-1 ring-foreground/10">
      <PageIcon icon={page.icon} fileId={page.icon_file_id} kind={page.kind} />
      <span className="truncate">{titleOf(page)}</span>
    </div>
  );
}
