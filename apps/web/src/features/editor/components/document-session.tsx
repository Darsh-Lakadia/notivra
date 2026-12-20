"use client";

import { useQueryClient } from "@tanstack/react-query";
import type { Editor } from "@tiptap/react";
import {
  createContext,
  type ReactNode,
  type RefObject,
  use,
  useEffect,
  useMemo,
  useRef,
  useSyncExternalStore,
} from "react";

import { useCurrentUser } from "@/features/auth";
import { canEdit, usePage } from "@/features/pages";
import { getPageQueryKey } from "@/lib/api/generated/@tanstack/react-query.gen";

import { DocumentConnection, type DocumentState, INITIAL_STATE } from "../connection";

interface Session {
  connection: DocumentConnection | null;
  state: DocumentState;
  editable: boolean;
  editorRef: RefObject<Editor | null>;
  /** Whether someone went on from the title to the content before the editor was there. */
  goesOnRef: RefObject<boolean>;
}

const SessionContext = createContext<Session | null>(null);

export function useDocumentSession(): Session {
  const session = use(SessionContext);
  if (!session) throw new Error("This needs a DocumentSession around it.");
  return session;
}

/** Opens a connection while somebody listens, which fits how React starts and stops effects. */
function createStore(userId: string, pageId: string) {
  let connection: DocumentConnection | null = null;
  let snapshot: Pick<Session, "connection" | "state"> = { connection, state: INITIAL_STATE };
  return {
    getSnapshot: () => snapshot,
    subscribe(onChange: () => void) {
      const opened = new DocumentConnection(userId, pageId, (state) => {
        snapshot = { connection: opened, state };
        onChange();
      });
      connection = opened;
      snapshot = { connection, state: opened.state };
      onChange();
      return () => opened.close();
    },
  };
}

const INITIAL_SNAPSHOT = { connection: null, state: INITIAL_STATE };

/** The content of one page, for everything on the page that shows it or changes it. */
export function DocumentSession({ pageId, children }: { pageId: string; children: ReactNode }) {
  const user = useCurrentUser();
  const page = usePage(pageId);
  const queryClient = useQueryClient();
  const store = useMemo(() => createStore(user.id, pageId), [user.id, pageId]);
  const { connection, state } = useSyncExternalStore(
    store.subscribe,
    store.getSnapshot,
    () => INITIAL_SNAPSHOT,
  );
  const editorRef = useRef<Editor | null>(null);
  const goesOnRef = useRef(false);

  // The page as the API knows it also has the access. Ask again when the gateway says otherwise,
  // unless there is something to rescue first.
  const { access, problem, unsaved } = state;
  const isOutdated = (access !== null && !page.deleted_at && access !== page.access) || problem;
  useEffect(() => {
    if (!isOutdated || (unsaved && problem !== "signed_out")) return;
    void queryClient.invalidateQueries({
      queryKey: getPageQueryKey({ path: { page_id: pageId } }),
    });
  }, [isOutdated, unsaved, problem, queryClient, pageId]);

  const editable = canEdit(access ?? page.access) && !page.deleted_at && !problem;
  const session = useMemo(
    () => ({ connection, state, editable, editorRef, goesOnRef }),
    [connection, state, editable],
  );
  return <SessionContext value={session}>{children}</SessionContext>;
}
