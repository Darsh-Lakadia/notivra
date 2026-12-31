"use client";

import {
  ArchiveRestore,
  CircleUser,
  type LucideIcon,
  MonitorSmartphone,
  HardDrive,
  Settings,
  SlidersHorizontal,
  Users,
} from "lucide-react";
import type { ComponentType } from "react";

import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { AccountSettings, DeviceSettings, PreferenceSettings } from "@/features/account";
import {
  canSeeMembers,
  DeletedWorkspaces,
  GeneralSettings,
  isManager,
  MemberSettings,
  StorageSettings,
  useWorkspace,
} from "@/features/workspaces";
import { cn } from "@/lib/utils";

import { type SettingsSection, useSettings } from "../store";

const SECTIONS: Record<
  SettingsSection,
  { title: string; icon: LucideIcon; content: ComponentType }
> = {
  account: { title: "Account", icon: CircleUser, content: AccountSettings },
  preferences: { title: "Preferences", icon: SlidersHorizontal, content: PreferenceSettings },
  devices: { title: "Devices", icon: MonitorSmartphone, content: DeviceSettings },
  deleted: { title: "Deleted workspaces", icon: ArchiveRestore, content: DeletedWorkspaces },
  general: { title: "General", icon: Settings, content: GeneralSettings },
  members: { title: "Members", icon: Users, content: MemberSettings },
  storage: { title: "Storage", icon: HardDrive, content: StorageSettings },
};

export function SettingsDialog() {
  const { section, close } = useSettings();

  return (
    <Dialog open={section !== null} onOpenChange={(open) => !open && close()}>
      <DialogContent className="flex h-[min(44rem,90dvh)] flex-col gap-0 overflow-hidden p-0 sm:max-w-4xl md:flex-row">
        <DialogDescription className="sr-only">Your account and this workspace</DialogDescription>
        {section && <SettingsContent section={section} />}
      </DialogContent>
    </Dialog>
  );
}

function SettingsContent({ section }: { section: SettingsSection }) {
  const { role } = useWorkspace();
  const { title, content: Content } = SECTIONS[section];
  const groups: { label: string; sections: SettingsSection[] }[] = [
    { label: "Account", sections: ["account", "preferences", "devices", "deleted"] },
    {
      label: "Workspace",
      sections: [
        "general",
        ...(canSeeMembers(role) ? (["members"] as const) : []),
        ...(isManager(role) ? (["storage"] as const) : []),
      ],
    },
  ];

  return (
    <>
      <nav
        aria-label="Settings"
        className="flex shrink-0 gap-1 overflow-x-auto bg-sidebar p-2 pr-12 text-sidebar-foreground md:w-56 md:flex-col md:gap-4 md:overflow-y-auto md:p-3"
      >
        {groups.map(({ label, sections }) => (
          <div
            key={label}
            role="group"
            aria-label={label}
            className="flex gap-1 md:flex-col md:gap-px"
          >
            <p
              aria-hidden
              className="hidden px-2 py-1 text-xs font-medium text-muted-foreground md:block"
            >
              {label}
            </p>
            {sections.map((name) => (
              <SectionButton key={name} name={name} isCurrent={name === section} />
            ))}
          </div>
        ))}
      </nav>
      <div
        key={section}
        className="min-h-0 min-w-0 flex-1 overflow-y-auto px-5 py-6 md:px-12 md:py-9"
      >
        <DialogTitle className="mb-7 text-xl leading-tight font-semibold">{title}</DialogTitle>
        <Content />
      </div>
    </>
  );
}

function SectionButton({ name, isCurrent }: { name: SettingsSection; isCurrent: boolean }) {
  const open = useSettings((state) => state.open);
  const { title, icon: Icon } = SECTIONS[name];

  return (
    <button
      type="button"
      aria-current={isCurrent ? "page" : undefined}
      className={cn(
        "flex h-8 shrink-0 items-center gap-2 rounded-md px-2 text-left text-sm whitespace-nowrap outline-none hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring",
        isCurrent && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
      )}
      onClick={() => open(name)}
    >
      <Icon aria-hidden className="size-4" />
      {title}
    </button>
  );
}
