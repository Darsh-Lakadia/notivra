"use client";

import { CloudAlert, CloudCheck, CloudOff, type LucideIcon, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

import type { SaveStatus as Status } from "../connection";

import { useDocumentSession } from "./document-session";

const STATUS: Record<Status, { label: string; hint: string; Icon: LucideIcon }> = {
  saved: { label: "Saved", hint: "All changes are on the server.", Icon: CloudCheck },
  saving: { label: "Saving…", hint: "Your last changes are on their way.", Icon: RefreshCw },
  synchronizing: {
    label: "Synchronizing…",
    hint: "Exchanging changes with the server.",
    Icon: RefreshCw,
  },
  offline: {
    label: "Offline",
    hint: "You can keep writing. Changes stay on this device and are sent once you are online.",
    Icon: CloudOff,
  },
  failed: {
    label: "Save failed",
    hint: "The server does not answer. Your changes are kept on this device and sent again by themselves.",
    Icon: CloudAlert,
  },
};

/** Whether the changes are safe. Only people who can make changes see it. */
export function SaveStatus() {
  const { connection, state, editable } = useDocumentSession();
  if (!editable || !connection) return null;
  const { label, hint, Icon } = STATUS[state.status];
  const isBad = state.status === "failed";

  return (
    <div className="flex shrink-0 items-center text-[0.8125rem] text-muted-foreground">
      <Tooltip>
        <TooltipTrigger asChild>
          <span
            role="status"
            tabIndex={0}
            data-status={state.status}
            className={cn(
              "flex h-7 items-center gap-1.5 rounded-md px-1.5 outline-none focus-visible:ring-2 focus-visible:ring-ring",
              isBad && "text-destructive",
            )}
          >
            <Icon aria-hidden className="size-4" />
            <span className={cn(state.status === "saved" && "sr-only sm:not-sr-only")}>
              {label}
            </span>
          </span>
        </TooltipTrigger>
        <TooltipContent className="max-w-64">{hint}</TooltipContent>
      </Tooltip>
      {isBad && (
        <Button variant="ghost" size="sm" onClick={connection.retry}>
          Try again
        </Button>
      )}
    </div>
  );
}
