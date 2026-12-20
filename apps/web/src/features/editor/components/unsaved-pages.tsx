"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { useCurrentUser } from "@/features/auth";
import { titleOf } from "@/features/pages";
import { listUnsaved } from "@/lib/local-documents";

import { DocumentConnection, type DocumentState } from "../connection";

import { needsRescue, RescueNotice } from "./rescue-notice";

interface Stuck {
  pageId: string;
  connection: DocumentConnection;
  state: DocumentState;
}

/** Sends what was written offline on pages that are not open now. */
export function UnsavedPages() {
  const { id: userId } = useCurrentUser();
  const { pageId: openPageId } = useParams<{ pageId?: string }>();
  const [stuck, setStuck] = useState<Stuck | null>(null);

  useEffect(() => {
    const connections = new Map<string, DocumentConnection>();

    const send = () => {
      if (!navigator.onLine) return;
      for (const pageId of listUnsaved(userId)) {
        if (pageId === openPageId || connections.has(pageId)) continue;
        const connection = new DocumentConnection(userId, pageId, (state) => {
          if (needsRescue(state)) setStuck((first) => first ?? { pageId, connection, state });
          else if (!state.unsaved) {
            connection.destroy();
            connections.delete(pageId);
          }
        });
        connections.set(pageId, connection);
      }
    };

    send();
    window.addEventListener("online", send);
    return () => {
      window.removeEventListener("online", send);
      for (const connection of connections.values()) connection.destroy();
      setStuck(null);
    };
  }, [userId, openPageId]);

  if (!stuck) return null;
  return (
    <RescueNotice
      key={stuck.pageId}
      connection={stuck.connection}
      state={stuck.state}
      title={titleOf({ title: stuck.connection.title.toJSON() })}
      onDiscarded={() => setStuck(null)}
    />
  );
}
