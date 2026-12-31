"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import { refreshThreads } from "@/features/comments";
import { refreshInbox } from "@/features/inbox";
import { refreshPages } from "@/features/pages";

/** What the realtime service says, by ID only: the browser loads what changed itself. */
interface LiveEvent {
  type: "notifications" | "comments" | "pages";
  workspace_id: string;
  page_id?: string;
}

const FIRST_RETRY = 1000;
const MAX_RETRY = 30_000;
// Typing a title tells the sidebar several times a second.
const PAGES_DELAY = 800;
// Closed by the server because the session ended, or the user lost access to everything.
const UNAUTHENTICATED = 4401;

/** Keeps the inbox, the comments and the sidebar up to date with what others do. */
export function useLiveEvents(workspaceId: string) {
  const client = useQueryClient();

  useEffect(() => {
    let socket: WebSocket | null = null;
    let retry = FIRST_RETRY;
    let retryTimer: number | undefined;
    let pagesTimer: number | undefined;
    let stopped = false;
    let missed = false;

    const refreshPagesSoon = () => {
      window.clearTimeout(pagesTimer);
      pagesTimer = window.setTimeout(() => void refreshPages(client, workspaceId), PAGES_DELAY);
    };

    const handle = (event: LiveEvent) => {
      switch (event.type) {
        case "notifications":
          void refreshInbox(client);
          break;
        case "comments":
          if (event.page_id) void refreshThreads(client, event.page_id);
          break;
        case "pages":
          if (event.workspace_id === workspaceId) refreshPagesSoon();
          break;
      }
    };

    const connect = () => {
      window.clearTimeout(retryTimer);
      if (stopped || !navigator.onLine) return;
      const url = new URL("/ws/events", window.location.href);
      url.protocol = url.protocol.replace("http", "ws");
      const current = new WebSocket(url);
      socket = current;
      current.onopen = () => {
        retry = FIRST_RETRY;
        // What happened while there was no connection.
        if (missed) {
          void refreshInbox(client);
          refreshPagesSoon();
        }
        missed = false;
      };
      current.onmessage = ({ data }) => {
        if (typeof data !== "string") return;
        try {
          handle(JSON.parse(data) as LiveEvent);
        } catch (error) {
          if (!(error instanceof SyntaxError)) throw error;
        }
      };
      current.onclose = ({ code }) => {
        if (socket !== current || stopped) return;
        socket = null;
        missed = true;
        if (code === UNAUTHENTICATED) return;
        retryTimer = window.setTimeout(connect, retry);
        retry = Math.min(retry * 2, MAX_RETRY);
      };
    };

    const onOnline = () => {
      if (!socket) connect();
    };
    window.addEventListener("online", onOnline);
    connect();
    return () => {
      stopped = true;
      window.removeEventListener("online", onOnline);
      window.clearTimeout(retryTimer);
      window.clearTimeout(pagesTimer);
      socket?.close();
    };
  }, [client, workspaceId]);
}
