"use client";

import { Star } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useWorkspace } from "@/features/workspaces";
import type { PageSummary } from "@/lib/api/generated/types.gen";

import { usePage } from "../hooks/use-page";
import { usePageActions } from "../hooks/use-page-actions";
import { canManage, pageHref, titleOf } from "../utils/page";

import { PageIcon } from "./page-icon";
import { PageMenu } from "./page-menu";
import { SharePopover } from "./share-popover";

/** Where the page is, and what can be done with it. */
interface PageHeaderProps {
  pageId: string;
  /** Shown before the buttons. */
  children?: ReactNode;
}

export function PageHeader({ pageId, children }: PageHeaderProps) {
  const page = usePage(pageId);
  const { isFavorite, toggleFavorite } = usePageActions(pageId);

  return (
    <>
      <Breadcrumbs page={page} ancestors={page.breadcrumbs} />
      {!page.deleted_at && (
        <div className="ml-auto flex shrink-0 items-center">
          {children}
          <SharePopover pageId={page.id} canManage={canManage(page.access)} />
          <Button
            variant="ghost"
            size="icon-sm"
            aria-pressed={isFavorite}
            title={isFavorite ? "Remove from favorites" : "Add to favorites"}
            aria-label="Favorite"
            onClick={toggleFavorite}
          >
            <Star className={isFavorite ? "fill-amber-400 text-amber-400" : undefined} />
          </Button>
          <PageMenu page={page} />
        </div>
      )}
    </>
  );
}

const crumbStyle =
  "flex h-7 min-w-0 items-center gap-1 rounded-md px-1.5 text-sm outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring";

/** Deep pages show the first and the last page above them, and the others in a menu. */
function Breadcrumbs({ page, ancestors }: { page: PageSummary; ancestors: PageSummary[] }) {
  const { id: workspaceId } = useWorkspace();
  const [first, ...rest] = ancestors;
  const last = rest.pop();

  const crumb = (item: PageSummary) => (
    <li className="hidden min-w-0 items-center sm:flex">
      <Link href={pageHref(workspaceId, item.id)} className={crumbStyle}>
        <PageIcon
          icon={item.icon}
          fileId={item.icon_file_id}
          kind={item.kind}
          className="text-sm"
        />
        <span className="max-w-40 truncate">{titleOf(item)}</span>
      </Link>
      <Separator />
    </li>
  );

  return (
    <nav aria-label="Breadcrumbs" className="min-w-0">
      <ol className="flex min-w-0 items-center text-muted-foreground">
        {first && crumb(first)}
        {rest.length > 0 && (
          <li className="hidden items-center sm:flex">
            <DropdownMenu>
              <DropdownMenuTrigger className={crumbStyle} aria-label="More pages above">
                …
              </DropdownMenuTrigger>
              <DropdownMenuContent className="max-h-80 w-64">
                {rest.map((item) => (
                  <DropdownMenuItem key={item.id} asChild>
                    <Link href={pageHref(workspaceId, item.id)}>
                      <PageIcon icon={item.icon} fileId={item.icon_file_id} kind={item.kind} />
                      <span className="truncate">{titleOf(item)}</span>
                    </Link>
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
            <Separator />
          </li>
        )}
        {last && crumb(last)}
        <li
          aria-current="page"
          className="flex min-w-0 items-center gap-1 px-1.5 text-sm text-foreground"
        >
          <PageIcon
            icon={page.icon}
            fileId={page.icon_file_id}
            kind={page.kind}
            className="text-sm"
          />
          <span className="truncate">{titleOf(page)}</span>
        </li>
      </ol>
    </nav>
  );
}

function Separator() {
  return (
    <span aria-hidden className="text-muted-foreground/60">
      /
    </span>
  );
}
