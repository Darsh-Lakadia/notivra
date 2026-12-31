"use client";

import "../editor.css";

import type { EditorState } from "@tiptap/pm/state";
import { type Editor, EditorContent, useEditor, useEditorState } from "@tiptap/react";
import { useEffect, useMemo, useState } from "react";

import { PagesInside } from "@/features/pages";
import type { PageResponse } from "@/lib/api/generated/types.gen";

import { threadAt, useComments } from "../comments";
import type { DocumentConnection } from "../connection";
import { editingExtensions, schemaExtensions } from "../extensions";
import { CommentHighlights, refreshHighlights } from "../extensions/comment";
import { CollaborationCursors } from "../extensions/cursors";
import { FileDrop } from "../extensions/file-drop";
import { createSuggestionStore, Suggestions } from "../extensions/suggestions";
import { useSuggestionSources } from "../hooks/use-suggestion-sources";

import { BlockHandle } from "./block-handle";
import { useDocumentSession } from "./document-session";
import { SuggestionMenu } from "./suggestion-menu";
import { TableMenu } from "./table-menu";
import { TextToolbar } from "./text-toolbar";

interface DocumentEditorProps {
  page: PageResponse;
  connection: DocumentConnection;
}

// From this many blocks on, the browser skips the work for blocks that are off screen.
const LONG_DOCUMENT = 200;

export function DocumentEditor({ page, connection }: DocumentEditorProps) {
  const { editable, editorRef, goesOnRef } = useDocumentSession();
  const [store] = useState(createSuggestionStore);
  const sources = useSuggestionSources(page.id);
  const extensions = useMemo(
    () => [
      ...schemaExtensions,
      ...editingExtensions(connection.doc),
      Suggestions.configure({ sources, store }),
      FileDrop.configure({ pageId: page.id }),
      CommentHighlights.configure({ read: readHighlights }),
      CollaborationCursors.configure({ awareness: connection.awareness }),
    ],
    [connection, sources, store, page.id],
  );
  const editor = useEditor(
    {
      extensions,
      editable,
      // This component never runs on the server.
      immediatelyRender: true,
      editorProps: {
        attributes: (state) => ({
          class: "document",
          role: "textbox",
          "aria-label": "Page content",
          "data-long": String(state.doc.childCount > LONG_DOCUMENT),
        }),
      },
    },
    [extensions],
  );

  useEffect(() => {
    if (editor.isEditable !== editable) editor.setEditable(editable);
  }, [editor, editable]);

  useEffect(() => {
    // React may connect this component again with an editor that is about to be replaced.
    if (editor.isDestroyed) return;
    editorRef.current = editor;
    if (goesOnRef.current) editor.commands.focus("start");
    goesOnRef.current = false;
    return () => {
      editorRef.current = null;
    };
  }, [editorRef, goesOnRef, editor]);

  useEffect(
    () =>
      useComments.subscribe((state, previous) => {
        const changed =
          state.openThreadIds !== previous.openThreadIds ||
          state.activeThreadId !== previous.activeThreadId ||
          state.draft !== previous.draft;
        if (changed && !editor.isDestroyed) refreshHighlights(editor.view);
      }),
    [editor],
  );

  const linked = useEditorState({
    editor,
    selector: ({ editor: current }) => findLinkedPages(current.state),
  });

  return (
    <>
      <EditorContent
        editor={editor}
        className="mt-4"
        onClick={(event) => {
          const threadId = threadAt(event.target);
          const { openThreadIds, focusThread } = useComments.getState();
          if (threadId && openThreadIds.includes(threadId)) focusThread(threadId);
        }}
      />
      {editable && (
        <>
          <BlockHandle editor={editor} />
          <TextToolbar editor={editor} />
          <TableMenu editor={editor} />
          <SuggestionMenu editor={editor} store={store} />
        </>
      )}
      <PagesInside page={page} except={linked} />
      {editable && (
        // Like the empty part of a sheet of paper. The keyboard gets there with the arrow keys.
        <div
          aria-hidden
          className="h-[30vh] cursor-text"
          onMouseDown={(event) => {
            event.preventDefault();
            writeAtEnd(editor);
          }}
        />
      )}
    </>
  );
}

function readHighlights() {
  const { openThreadIds, draft, activeThreadId } = useComments.getState();
  const open = new Set(openThreadIds);
  if (draft) open.add(draft.threadId);
  return { open, active: activeThreadId };
}

function findLinkedPages({ doc }: EditorState): string[] {
  const ids: string[] = [];
  doc.descendants((node) => {
    if (node.type.name === "pageLink" || node.type.name === "databaseView") {
      ids.push(node.attrs.id as string);
    }
    return !node.isTextblock;
  });
  return ids;
}

function writeAtEnd(editor: Editor): void {
  const { doc } = editor.state;
  const { lastChild } = doc;
  if (lastChild?.type.name === "paragraph" && lastChild.childCount === 0) {
    editor.commands.focus("end");
    return;
  }
  editor.chain().insertContentAt(doc.content.size, { type: "paragraph" }).focus("end").run();
}
