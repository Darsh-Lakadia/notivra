"use client";

import {
  Archive,
  FileUp,
  House,
  Inbox,
  type LucideIcon,
  Search,
  Settings,
  SquarePen,
  Trash2,
  UserPlus,
} from "lucide-react";
import type { Route } from "next";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ComponentProps, ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { InboxPopover, useUnreadCount } from "@/features/inbox";
import { HiddenPages, SidebarPages, useCreatePage, useImportPage } from "@/features/pages";
import { useSearchDialog } from "@/features/search";
import { useSettings } from "@/features/settings";
import { canCreatePages, canInvite, useWorkspace, WorkspaceSwitcher } from "@/features/workspaces";
import { cn } from "@/lib/utils";

interface SidebarProps {
  /** The button that hides the sidebar. */
  closeButton?: ReactNode;
  /** Called when the user chose something, so a sidebar that covers the page can close. */
  onNavigate?: () => void;
}

export function Sidebar({ closeButton, onNavigate }: SidebarProps) {
  const workspace = useWorkspace();
  const openSettings = useSettings((state) => state.open);
  const { createPage, isPending } = useCreatePage();
  const openSearch = useSearchDialog((state) => state.open);
  const unread = useUnreadCount(workspace.id);
  const importPage = useImportPage();

  return (
    <div className="flex h-full flex-col text-sidebar-foreground">
      <div className="flex items-center gap-1 p-2">
        <WorkspaceSwitcher />
        {closeButton}
        {canCreatePages(workspace.role) && (
          <Button
            variant="ghost"
            size="icon-sm"
            className="text-muted-foreground"
            title="New page"
            aria-label="New page"
            disabled={isPending}
            onClick={() => {
              onNavigate?.();
              createPage(null);
            }}
          >
            <SquarePen />
          </Button>
        )}
      </div>
      <nav aria-label="Workspace" className="flex flex-col gap-px px-2">
        <SidebarButton
          icon={Search}
          aria-keyshortcuts="Control+K Meta+K"
          onClick={() => {
            onNavigate?.();
            openSearch();
          }}
        >
          Search
          <kbd className="ml-auto font-sans text-xs font-normal text-muted-foreground">Ctrl K</kbd>
        </SidebarButton>
        <SidebarLink href={`/w/${workspace.id}` as Route} icon={House} onClick={onNavigate}>
          Home
        </SidebarLink>
        <InboxPopover onNavigate={onNavigate}>
          <SidebarButton icon={Inbox} aria-label={unread ? `Inbox, ${unread} unread` : "Inbox"}>
            Inbox
            {unread > 0 && (
              <span className="ml-auto min-w-5 rounded-full bg-primary px-1.5 text-center text-xs leading-5 font-medium text-primary-foreground tabular-nums">
                {unread > 99 ? "99+" : unread}
              </span>
            )}
          </SidebarButton>
        </InboxPopover>
        <SidebarButton
          icon={Settings}
          onClick={() => {
            onNavigate?.();
            openSettings("account");
          }}
        >
          Settings
        </SidebarButton>
        {canInvite(workspace) && (
          <SidebarButton
            icon={UserPlus}
            onClick={() => {
              onNavigate?.();
              openSettings("members");
            }}
          >
            Invite people
          </SidebarButton>
        )}
      </nav>
      <SidebarPages onNavigate={onNavigate} />
      <div className="flex flex-col gap-px border-t border-sidebar-border p-2">
        {canCreatePages(workspace.role) && (
          <SidebarButton
            icon={FileUp}
            onClick={() => {
              onNavigate?.();
              void importPage();
            }}
          >
            Import
          </SidebarButton>
        )}
        <HiddenPages kind="archive" onNavigate={onNavigate}>
          <SidebarButton icon={Archive}>Archive</SidebarButton>
        </HiddenPages>
        <HiddenPages kind="trash" onNavigate={onNavigate}>
          <SidebarButton icon={Trash2}>Trash</SidebarButton>
        </HiddenPages>
      </div>
    </div>
  );
}

const rowStyle =
  "flex h-7.5 w-full items-center gap-2 rounded-md px-2 text-left text-sm font-medium outline-none hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring aria-expanded:bg-sidebar-accent";

interface SidebarLinkProps {
  href: Route;
  icon: LucideIcon;
  children: string;
  onClick: (() => void) | undefined;
}

function SidebarLink({ icon: Icon, children, href, onClick }: SidebarLinkProps) {
  const isCurrent = usePathname() === href;

  return (
    <Link
      href={href}
      aria-current={isCurrent ? "page" : undefined}
      className={cn(rowStyle, isCurrent && "bg-sidebar-accent text-sidebar-accent-foreground")}
      {...(onClick && { onClick })}
    >
      <Icon aria-hidden className="size-4.5 shrink-0" />
      {children}
    </Link>
  );
}

function SidebarButton({
  icon: Icon,
  children,
  ...props
}: ComponentProps<"button"> & { icon: LucideIcon }) {
  return (
    <button type="button" className={rowStyle} {...props}>
      <Icon aria-hidden className="size-4.5 shrink-0" />
      {children}
    </button>
  );
}
