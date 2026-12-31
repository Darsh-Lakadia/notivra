"use client";

import { MessageSquare } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import { useComments } from "@/features/editor";

import { useThreads } from "../hooks/use-threads";

/** Opens the comments of the page, and tells the text which threads are open. */
export function CommentsButton({ pageId }: { pageId: string }) {
  const threads = useThreads(pageId);
  const { panelOpen, setPanelOpen, setOpenThreadIds } = useComments();
  const open = threads.data?.filter(({ status }) => status === "open") ?? [];
  const openIds = open.map(({ id }) => id).join(" ");
  useOpenFromLink();

  useEffect(() => {
    setOpenThreadIds(openIds ? openIds.split(" ") : []);
  }, [openIds, setOpenThreadIds]);

  // Another page starts without a thread being written or chosen.
  useEffect(
    () => () => useComments.setState({ draft: null, activeThreadId: null, openThreadIds: [] }),
    [pageId],
  );

  return (
    <Button
      variant="ghost"
      size="sm"
      className="text-muted-foreground"
      aria-label={open.length ? `Comments, ${open.length} open` : "Comments"}
      aria-pressed={panelOpen}
      title="Comments"
      onClick={() => setPanelOpen(!panelOpen)}
    >
      <MessageSquare />
      {open.length > 0 && <span className="tabular-nums">{open.length}</span>}
    </Button>
  );
}

/** A link from the inbox, such as …?thread=…, opens that thread. */
function useOpenFromLink() {
  const threadId = useSearchParams().get("thread");
  const focusThread = useComments((state) => state.focusThread);
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!threadId) return;
    focusThread(threadId);
    router.replace(pathname as Parameters<typeof router.replace>[0], { scroll: false });
  }, [threadId, focusThread, router, pathname]);
}
