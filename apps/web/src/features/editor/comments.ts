import type { Editor } from "@tiptap/react";
import { create } from "zustand";

import { useDocumentSession } from "./components/document-session";

/** A thread being written, on text that is marked already. */
export interface CommentDraft {
  threadId: string;
  quote: string;
}

interface CommentsState {
  panelOpen: boolean;
  /** The thread to show and highlight more. */
  activeThreadId: string | null;
  draft: CommentDraft | null;
  /** Highlighted in the text. The others are resolved, or not there yet. */
  openThreadIds: string[];
  setPanelOpen: (open: boolean) => void;
  focusThread: (threadId: string | null) => void;
  setDraft: (draft: CommentDraft | null) => void;
  setOpenThreadIds: (ids: string[]) => void;
}

/** Shared by the text, its toolbar and the comments panel of the page that is open. */
export const useComments = create<CommentsState>((set) => ({
  panelOpen: false,
  activeThreadId: null,
  draft: null,
  openThreadIds: [],
  setPanelOpen: (panelOpen) => set({ panelOpen }),
  focusThread: (activeThreadId) =>
    set({ activeThreadId, ...(activeThreadId && { panelOpen: true }) }),
  setDraft: (draft) =>
    set({ draft, ...(draft && { panelOpen: true, activeThreadId: draft.threadId }) }),
  setOpenThreadIds: (openThreadIds) => set({ openThreadIds }),
}));

/** Start a thread on the selected text. */
export function startInlineComment(editor: Editor): void {
  const { from, to } = editor.state.selection;
  const quote = editor.state.doc.textBetween(from, to, " ", " ").trim();
  const threadId = crypto.randomUUID();
  editor.chain().setMark("comment", { threadId }).run();
  useComments.getState().setDraft({ threadId, quote });
}

/** What the comments panel can do with the text of the page. */
export function useCommentControls() {
  const { editorRef } = useDocumentSession();

  return {
    /** Removes the thread's mark, when the thread is gone. */
    removeMarks: (threadId: string) => {
      const editor = editorRef.current;
      if (!editor?.isEditable) return;
      const { state } = editor;
      const type = state.schema.marks.comment;
      if (!type) return;
      const transaction = state.tr;
      state.doc.descendants((node, position) => {
        const mark = node.marks.find(
          (item) => item.type === type && item.attrs.threadId === threadId,
        );
        if (mark) transaction.removeMark(position, position + node.nodeSize, mark);
      });
      if (transaction.docChanged) editor.view.dispatch(transaction);
    },
    /** Scrolls to the text of the thread. */
    showText: (threadId: string) => {
      const element = editorRef.current?.view.dom.querySelector(
        `[data-comment="${CSS.escape(threadId)}"]`,
      );
      element?.scrollIntoView({ block: "center", behavior: "smooth" });
    },
  };
}

/** Which thread a click in the text was on. */
export function threadAt(target: EventTarget | null): string | null {
  const element = target instanceof Element ? target.closest("[data-comment]") : null;
  return element instanceof HTMLElement ? (element.dataset.comment ?? null) : null;
}
