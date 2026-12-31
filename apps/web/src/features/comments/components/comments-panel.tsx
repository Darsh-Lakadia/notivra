"use client";

import type { JSONContent } from "@tiptap/core";
import { Check, MoreHorizontal, RotateCcw, X } from "lucide-react";
import { useEffect, useState } from "react";

import { PersonAvatar } from "@/components/shared/person-avatar";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useCurrentUser } from "@/features/auth";
import { CommentEditor, CommentText, useCommentControls, useComments } from "@/features/editor";
import { timeAgo, usePage } from "@/features/pages";
import type { CommentResponse, ThreadResponse } from "@/lib/api/generated/types.gen";
import { cn } from "@/lib/utils";

import { useThreadActions, useThreads } from "../hooks/use-threads";

const COMMENTERS = ["can_comment", "can_edit", "full_access"];

type Filter = "open" | "resolved";

/** The actions show their errors themselves. */
const shownAlready = () => undefined;

/** The comments of a page, beside it. */
export function CommentsPanel({ pageId }: { pageId: string }) {
  const { panelOpen, setPanelOpen, draft, activeThreadId } = useComments();
  // Chosen while a thread was active. Choosing another thread shows where it is.
  const [chosen, setChosen] = useState<{ filter: Filter; threadId: string | null }>({
    filter: "open",
    threadId: null,
  });
  const threads = useThreads(pageId);
  const page = usePage(pageId);
  const canComment = COMMENTERS.includes(page.access) && !page.deleted_at;

  // A thread chosen in the text, or from the inbox, may be one that is resolved.
  const active = threads.data?.find(({ id }) => id === activeThreadId);
  const activeStatus = active?.status;
  const filter: Filter =
    activeStatus && chosen.threadId !== activeThreadId ? activeStatus : chosen.filter;
  const shown = threads.data?.filter(({ status }) => status === filter) ?? [];
  useEffect(() => {
    if (!activeThreadId) return;
    document
      .getElementById(`thread-${activeThreadId}`)
      ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [activeThreadId, filter]);

  if (!panelOpen) return null;

  return (
    <aside
      aria-label="Comments"
      className="fixed inset-y-0 right-0 z-30 flex w-full max-w-sm flex-col border-l bg-background shadow-lg md:static md:z-auto md:w-80 md:shrink-0 md:shadow-none"
    >
      <div className="flex h-11 shrink-0 items-center gap-1 border-b px-3">
        <h2 className="mr-auto text-sm font-semibold">Comments</h2>
        <div role="radiogroup" aria-label="Show" className="flex rounded-md bg-muted p-0.5">
          {(["open", "resolved"] as const).map((value) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={filter === value}
              className="rounded-sm px-2 py-0.5 text-xs font-medium text-muted-foreground capitalize outline-none focus-visible:ring-2 focus-visible:ring-ring aria-checked:bg-background aria-checked:text-foreground aria-checked:shadow-xs"
              onClick={() => setChosen({ filter: value, threadId: activeThreadId })}
            >
              {value}
            </button>
          ))}
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label="Close comments"
          title="Close comments"
          onClick={() => setPanelOpen(false)}
        >
          <X />
        </Button>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto p-3">
        {draft && <DraftThread pageId={pageId} />}
        {canComment && filter === "open" && !draft && <NewPageComment pageId={pageId} />}
        {threads.isPending ? (
          <p className="px-1 text-sm text-muted-foreground">Loading comments…</p>
        ) : threads.isError ? (
          <p className="px-1 text-sm text-destructive">The comments could not be loaded.</p>
        ) : shown.length === 0 && !draft ? (
          <p className="px-1 py-6 text-center text-sm text-muted-foreground">
            {filter === "open"
              ? "No open comments. Select text in the page to comment on it."
              : "No resolved comments."}
          </p>
        ) : (
          shown.map((thread) => (
            <ThreadCard
              key={thread.id}
              thread={thread}
              pageId={pageId}
              canComment={canComment}
              canManage={page.access === "full_access"}
              now={threads.dataUpdatedAt}
            />
          ))
        )}
      </div>
    </aside>
  );
}

function DraftThread({ pageId }: { pageId: string }) {
  const { draft, setDraft, focusThread } = useComments();
  const { removeMarks } = useCommentControls();
  const { start } = useThreadActions(pageId);
  if (!draft) return null;

  return (
    <div className="rounded-lg border p-3 shadow-xs ring-2 ring-amber-300/60">
      <Quote text={draft.quote} />
      <CommentEditor
        key={draft.threadId}
        pageId={pageId}
        placeholder="Add a comment…"
        submitLabel="Comment"
        autoFocus
        onSubmit={async (body) => {
          await start({ id: draft.threadId, body, quote: draft.quote });
          setDraft(null);
          focusThread(draft.threadId);
        }}
        onCancel={() => {
          removeMarks(draft.threadId);
          setDraft(null);
        }}
        className="mt-2"
      />
    </div>
  );
}

function NewPageComment({ pageId }: { pageId: string }) {
  const { start } = useThreadActions(pageId);
  const user = useCurrentUser();

  return (
    <div className="flex items-start gap-2 rounded-lg border px-3 py-2">
      <PersonAvatar person={user} className="mt-1 size-5" />
      <CommentEditor
        pageId={pageId}
        placeholder="Comment on this page…"
        submitLabel="Comment"
        onSubmit={(body) => start({ id: crypto.randomUUID(), body })}
        className="min-w-0 flex-1"
      />
    </div>
  );
}

function Quote({ text, onClick }: { text: string | null; onClick?: () => void }) {
  if (!text) return null;
  const style =
    "block w-full border-l-2 border-amber-400 pl-2 text-left text-sm text-muted-foreground";
  return onClick ? (
    <button
      type="button"
      className={cn(style, "line-clamp-3 hover:text-foreground")}
      onClick={onClick}
    >
      {text}
    </button>
  ) : (
    <p className={cn(style, "line-clamp-3")}>{text}</p>
  );
}

interface ThreadCardProps {
  thread: ThreadResponse;
  pageId: string;
  canComment: boolean;
  canManage: boolean;
  now: number;
}

function ThreadCard({ thread, pageId, canComment, canManage, now }: ThreadCardProps) {
  const { activeThreadId, focusThread } = useComments();
  const { showText, removeMarks } = useCommentControls();
  const actions = useThreadActions(pageId);
  const user = useCurrentUser();
  const [confirmsDelete, setConfirmsDelete] = useState(false);
  const isOpen = thread.status === "open";
  const isActive = activeThreadId === thread.id;
  const canDelete = canManage || thread.created_by === user.id;

  const forget = () => {
    if (thread.is_inline) removeMarks(thread.id);
    if (isActive) focusThread(null);
  };

  return (
    <article
      id={`thread-${thread.id}`}
      aria-label={thread.quote ? `Comments on “${thread.quote}”` : "Comments on the page"}
      className={cn(
        "group/thread rounded-lg border p-3 transition-shadow",
        isActive ? "shadow-sm ring-2 ring-amber-300/60" : "hover:shadow-xs",
      )}
      onFocusCapture={() => {
        if (!isActive) focusThread(thread.id);
      }}
    >
      <div className="mb-2 flex items-start gap-1">
        <div className="min-w-0 flex-1">
          {thread.is_inline ? (
            <Quote
              text={thread.quote}
              onClick={() => {
                focusThread(thread.id);
                showText(thread.id);
              }}
            />
          ) : (
            <p className="text-xs font-medium text-muted-foreground">On the page</p>
          )}
        </div>
        {canComment && (
          <Button
            variant="ghost"
            size="icon-sm"
            className="size-6 text-muted-foreground"
            aria-label={isOpen ? "Resolve" : "Reopen"}
            title={isOpen ? "Resolve" : "Reopen"}
            onClick={() => {
              // Otherwise the list would follow it to the resolved ones.
              if (isOpen && isActive) focusThread(null);
              actions.setResolved(thread.id, isOpen).catch(shownAlready);
            }}
          >
            {isOpen ? <Check /> : <RotateCcw />}
          </Button>
        )}
        {canDelete && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon-sm"
                className="size-6 text-muted-foreground"
                aria-label="Thread actions"
              >
                <MoreHorizontal />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem variant="destructive" onSelect={() => setConfirmsDelete(true)}>
                Delete thread
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
      </div>
      {thread.status === "resolved" && thread.resolved_at && (
        <p className="mb-2 text-xs text-muted-foreground">
          Resolved {timeAgo(thread.resolved_at, now)}
        </p>
      )}
      <ol className="space-y-3">
        {thread.comments.map((comment) => (
          <li key={comment.id}>
            <CommentItem
              comment={comment}
              pageId={pageId}
              canDelete={canManage || comment.author?.id === user.id}
              canEdit={canComment && comment.author?.id === user.id}
              now={now}
              onDelete={async () => {
                const rest = await actions.deleteComment(thread.id, comment.id);
                if (!rest) forget();
              }}
              onEdit={(body) => actions.edit(comment.id, body)}
            />
          </li>
        ))}
      </ol>
      {canComment && isOpen && (
        <CommentEditor
          pageId={pageId}
          placeholder="Reply…"
          submitLabel="Reply"
          onSubmit={(body) => actions.reply(thread.id, body)}
          className="mt-3 border-t pt-2"
        />
      )}
      <AlertDialog open={confirmsDelete} onOpenChange={setConfirmsDelete}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this thread?</AlertDialogTitle>
            <AlertDialogDescription>
              Its {thread.comments.length === 1 ? "comment" : `${thread.comments.length} comments`}{" "}
              will be deleted for everyone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => actions.deleteThread(thread.id).then(forget, shownAlready)}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </article>
  );
}

interface CommentItemProps {
  comment: CommentResponse;
  pageId: string;
  canEdit: boolean;
  canDelete: boolean;
  now: number;
  onEdit: (body: JSONContent) => Promise<unknown>;
  onDelete: () => Promise<void>;
}

function CommentItem({
  comment,
  pageId,
  canEdit,
  canDelete,
  now,
  onEdit,
  onDelete,
}: CommentItemProps) {
  const [isEditing, setIsEditing] = useState(false);
  const name = comment.author?.display_name ?? "Someone who left";

  return (
    <div className="group/comment flex gap-2">
      {comment.author ? (
        <PersonAvatar person={comment.author} className="mt-0.5 size-5" />
      ) : (
        <span aria-hidden className="mt-0.5 size-5 shrink-0 rounded-full bg-muted" />
      )}
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline gap-1.5">
          <span className="truncate text-sm font-medium">{name}</span>
          <time dateTime={comment.created_at} className="shrink-0 text-xs text-muted-foreground">
            {timeAgo(comment.created_at, now)}
          </time>
          {comment.edited_at && <span className="text-xs text-muted-foreground">(edited)</span>}
          {(canEdit || canDelete) && !isEditing && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  className="ml-auto size-5 self-center text-muted-foreground opacity-0 group-hover/comment:opacity-100 focus-visible:opacity-100 aria-expanded:opacity-100 pointer-coarse:opacity-100"
                  aria-label="Comment actions"
                >
                  <MoreHorizontal />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                {canEdit && (
                  <DropdownMenuItem onSelect={() => setIsEditing(true)}>
                    Edit comment
                  </DropdownMenuItem>
                )}
                {canDelete && (
                  <DropdownMenuItem
                    variant="destructive"
                    onSelect={() => onDelete().catch(shownAlready)}
                  >
                    Delete comment
                  </DropdownMenuItem>
                )}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
        {isEditing ? (
          <CommentEditor
            pageId={pageId}
            placeholder="Edit comment"
            submitLabel="Save"
            initial={comment.body as JSONContent}
            autoFocus
            onSubmit={async (body) => {
              await onEdit(body);
              setIsEditing(false);
            }}
            onCancel={() => setIsEditing(false)}
            className="rounded-md border px-2"
          />
        ) : (
          <CommentText body={comment.body as JSONContent} />
        )}
      </div>
    </div>
  );
}
