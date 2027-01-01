"use client";

import { CheckCheck, FileDown, FileUp } from "lucide-react";
import type { Route } from "next";
import { useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";

import { PersonAvatar } from "@/components/shared/person-avatar";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { downloadJobUrl, PageIcon, pageHref, timeAgo, titleOf } from "@/features/pages";
import { useWorkspace } from "@/features/workspaces";
import type { AccessLevel, NotificationResponse } from "@/lib/api/generated/types.gen";
import { cn } from "@/lib/utils";

import { useMarkRead, useNotifications, useUnreadCount } from "../hooks/use-inbox";

const LEVELS: Partial<Record<AccessLevel, string>> = {
  can_view: "can view",
  can_comment: "can comment",
  can_edit: "can edit",
  full_access: "full access",
};

interface InboxPopoverProps {
  /** The row in the sidebar that opens it. */
  children: ReactNode;
  onNavigate: (() => void) | undefined;
}

/** What happened that concerns the user in this workspace: mentions, replies, shared pages, and
 * their exports and imports. */
export function InboxPopover({ children, onNavigate }: InboxPopoverProps) {
  const [open, setOpen] = useState(false);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent
        side="right"
        align="start"
        sideOffset={8}
        className="flex max-h-[min(36rem,80vh)] w-[min(24rem,calc(100vw-1rem))] flex-col gap-0 p-0"
      >
        <InboxContent
          onOpen={() => {
            setOpen(false);
            onNavigate?.();
          }}
        />
      </PopoverContent>
    </Popover>
  );
}

function InboxContent({ onOpen }: { onOpen: () => void }) {
  const { id: workspaceId } = useWorkspace();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const list = useNotifications(workspaceId, unreadOnly, true);
  const unread = useUnreadCount(workspaceId);
  const markRead = useMarkRead(workspaceId);
  const router = useRouter();
  const notifications = list.data?.pages.flatMap((part) => part.data) ?? [];

  const open = (notification: NotificationResponse) => {
    if (!notification.read_at) markRead(notification.id);
    if (notification.type === "export_ready" && notification.job_id) {
      // The file downloads; the app stays where it is.
      window.location.assign(downloadJobUrl(notification.job_id));
      return onOpen();
    }
    if (!notification.page) return;
    const href = pageHref(workspaceId, notification.page.id);
    const thread = notification.thread_id ? `?thread=${notification.thread_id}` : "";
    router.push(`${href}${thread}` as Route);
    onOpen();
  };

  return (
    <>
      <div className="flex items-center gap-1 border-b px-3 py-2">
        <h2 className="mr-auto text-sm font-semibold">Inbox</h2>
        <div role="radiogroup" aria-label="Show" className="flex rounded-md bg-muted p-0.5">
          {[
            { value: false, label: "All" },
            { value: true, label: "Unread" },
          ].map(({ value, label }) => (
            <button
              key={label}
              type="button"
              role="radio"
              aria-checked={unreadOnly === value}
              className="rounded-sm px-2 py-0.5 text-xs font-medium text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring aria-checked:bg-background aria-checked:text-foreground aria-checked:shadow-xs"
              onClick={() => setUnreadOnly(value)}
            >
              {label}
            </button>
          ))}
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label="Mark all as read"
          title="Mark all as read"
          disabled={unread === 0}
          onClick={() => markRead(null)}
        >
          <CheckCheck />
        </Button>
      </div>
      <div className="flex-1 overflow-y-auto p-1">
        {list.isPending ? (
          <p className="px-3 py-6 text-center text-sm text-muted-foreground">Loading…</p>
        ) : list.isError ? (
          <p className="px-3 py-6 text-center text-sm text-destructive">
            The inbox could not be loaded.
          </p>
        ) : notifications.length === 0 ? (
          <p className="px-3 py-10 text-center text-sm text-muted-foreground">
            {unreadOnly
              ? "You have read everything."
              : "Mentions, replies to your comments and pages shared with you appear here."}
          </p>
        ) : (
          <ul aria-label="Notifications">
            {notifications.map((notification) => (
              <li key={notification.id}>
                <NotificationRow
                  notification={notification}
                  now={list.dataUpdatedAt}
                  onOpen={() => open(notification)}
                />
              </li>
            ))}
          </ul>
        )}
        {list.hasNextPage && (
          <Button
            variant="ghost"
            size="sm"
            className="w-full text-muted-foreground"
            disabled={list.isFetchingNextPage}
            onClick={() => void list.fetchNextPage()}
          >
            Show more
          </Button>
        )}
      </div>
    </>
  );
}

interface NotificationRowProps {
  notification: NotificationResponse;
  now: number;
  onOpen: () => void;
}

function NotificationRow({ notification, now, onOpen }: NotificationRowProps) {
  const { actor, page, excerpt, read_at: readAt } = notification;
  const name = actor?.display_name ?? "Someone";
  // About the user's own exports and imports, from nobody.
  const isOwnJob = notification.type === "export_ready" || notification.type === "import_done";
  const JobIcon = notification.type === "export_ready" ? FileDown : FileUp;

  return (
    <button
      type="button"
      className="flex w-full gap-2.5 rounded-md px-2.5 py-2 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
      onClick={onOpen}
    >
      {isOwnJob ? (
        <span
          aria-hidden
          className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground"
        >
          <JobIcon className="size-3.5" />
        </span>
      ) : actor ? (
        <PersonAvatar person={actor} className="mt-0.5 size-6" />
      ) : (
        <span aria-hidden className="mt-0.5 size-6 shrink-0 rounded-full bg-muted" />
      )}
      <span className="min-w-0 flex-1">
        <span className={cn("block text-sm", readAt && "text-muted-foreground")}>
          {!isOwnJob && <span className="font-medium text-foreground">{name} </span>}
          {describe(notification)}{" "}
          {page && (
            <span className="inline-flex max-w-full items-center gap-0.5 align-bottom font-medium text-foreground">
              <PageIcon
                icon={page.icon}
                fileId={page.icon_file_id}
                kind={page.kind}
                className="size-4 text-sm"
              />
              <span className="truncate">{titleOf(page)}</span>
            </span>
          )}
        </span>
        {excerpt && (
          <span className="mt-1 line-clamp-2 border-l-2 pl-2 text-sm text-muted-foreground">
            {excerpt}
          </span>
        )}
        <span className="mt-0.5 block text-xs text-muted-foreground">
          {timeAgo(notification.created_at, now)}
        </span>
      </span>
      {!readAt && (
        <span className="mt-2 size-2 shrink-0 rounded-full bg-primary">
          <span className="sr-only">Unread</span>
        </span>
      )}
    </button>
  );
}

function describe({ type, thread_id: threadId, access_level: level }: NotificationResponse) {
  switch (type) {
    case "mention":
      return threadId ? "mentioned you in a comment on" : "mentioned you in";
    case "comment_reply":
      return "replied to a comment on";
    case "share":
      return `gave you access (${(level && LEVELS[level]) ?? "can view"}) to`;
    case "invite":
      return "invited you to";
    case "export_ready":
      return "Your export is ready to download:";
    case "import_done":
      return "Your import is finished:";
  }
}
