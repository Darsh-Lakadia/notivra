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

import { personColor } from "@/components/shared/person-avatar";
import { useCurrentUser } from "@/features/auth";
import { canEdit, isEditable, usePage } from "@/features/pages";
import { getPageQueryKey } from "@/lib/api/generated/@tanstack/react-query.gen";

import { DocumentConnection, type DocumentState, INITIAL_STATE, type Person } from "../connection";

interface Session {
  pageId: string;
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
function createStore(person: Person, pageId: string) {
  let connection: DocumentConnection | null = null;
  let snapshot: Pick<Session, "connection" | "state"> = { connection, state: INITIAL_STATE };
  return {
    getSnapshot: () => snapshot,
    subscribe(onChange: () => void) {
      const opened = new DocumentConnection(
        person.id,
        pageId,
        (state) => {
          snapshot = { connection: opened, state };
          onChange();
        },
        person,
      );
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
  const { id: userId, display_name: name } = user;
  const store = useMemo(
    () => createStore({ id: userId, name, color: personColor(userId) }, pageId),
    [userId, name, pageId],
  );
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
  // In the trash or locked, the gateway allows looking only.
  const expected = page.deleted_at || page.is_locked ? "can_view" : page.access;
  const expectsLess = expected === "can_view" && access !== null && !canEdit(access);
  const isOutdated = (access !== null && access !== expected && !expectsLess) || problem;
  useEffect(() => {
    if (!isOutdated || (unsaved && problem !== "signed_out")) return;
    void queryClient.invalidateQueries({
      queryKey: getPageQueryKey({ path: { page_id: pageId } }),
    });
  }, [isOutdated, unsaved, problem, queryClient, pageId]);

  const editable = isEditable(page) && canEdit(access ?? page.access) && !problem;
  const session = useMemo(
    () => ({ pageId, connection, state, editable, editorRef, goesOnRef }),
    [pageId, connection, state, editable],
  );
  return <SessionContext value={session}>{children}</SessionContext>;
}
