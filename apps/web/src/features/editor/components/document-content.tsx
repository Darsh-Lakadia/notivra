"use client";

import { CloudOff } from "lucide-react";
import dynamic from "next/dynamic";
import { useEffect } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { usePage } from "@/features/pages";

import { useDocumentSession } from "./document-session";

const loadEditor = () => import("./document-editor");

const DocumentEditor = dynamic(() => loadEditor().then((module) => module.DocumentEditor), {
  ssr: false,
  loading: Loading,
});

/** The blocks of the page, as soon as they are complete. */
export function DocumentContent({ pageId }: { pageId: string }) {
  const page = usePage(pageId);
  const { connection, state } = useDocumentSession();

  // At the same time as the content.
  useEffect(() => void loadEditor(), []);

  if (connection && state.ready) return <DocumentEditor page={page} connection={connection} />;
  if (state.status === "offline" || state.status === "failed") {
    return (
      <p role="status" className="mt-6 flex items-center gap-2 text-muted-foreground">
        <CloudOff aria-hidden className="size-4 shrink-0" />
        This page is not on this device yet. It opens once you are online.
      </p>
    );
  }
  return state.problem ? null : <Loading />;
}

function Loading() {
  return (
    // Most pages open faster than this appears.
    <div
      role="status"
      aria-label="Loading the page"
      className="mt-6 animate-in space-y-3 delay-300 fill-mode-both fade-in"
    >
      <Skeleton className="h-4 w-11/12" />
      <Skeleton className="h-4 w-4/5" />
      <Skeleton className="h-4 w-2/3" />
    </div>
  );
}
