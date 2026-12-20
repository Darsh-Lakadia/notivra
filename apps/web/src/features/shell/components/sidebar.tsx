"use client";

import { House, type LucideIcon, Settings, UserPlus } from "lucide-react";
import type { Route } from "next";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { useSettings } from "@/features/settings";
import { canInvite, useWorkspace, WorkspaceSwitcher } from "@/features/workspaces";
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

  return (
    <div className="flex h-full flex-col text-sidebar-foreground">
      <div className="flex items-center gap-1 p-2">
        <WorkspaceSwitcher />
        {closeButton}
      </div>
      <nav aria-label="Workspace" className="flex flex-col gap-px px-2">
        <SidebarLink href={`/w/${workspace.id}` as Route} icon={House} onClick={onNavigate}>
          Home
        </SidebarLink>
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
    </div>
  );
}

const rowStyle =
  "flex h-7.5 w-full items-center gap-2 rounded-md px-2 text-left text-sm font-medium outline-none hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring";

interface SidebarItemProps {
  icon: LucideIcon;
  children: string;
  onClick: (() => void) | undefined;
}

function SidebarLink({ icon: Icon, children, href, onClick }: SidebarItemProps & { href: Route }) {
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

function SidebarButton({ icon: Icon, children, onClick }: SidebarItemProps) {
  return (
    <button type="button" className={rowStyle} onClick={onClick}>
      <Icon aria-hidden className="size-4.5 shrink-0" />
      {children}
    </button>
  );
}
