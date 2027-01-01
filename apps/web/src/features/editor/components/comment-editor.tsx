"use client";

import "../editor.css";

import { Extension, type JSONContent } from "@tiptap/core";
import { Mention } from "@tiptap/extension-mention";
import { Placeholder } from "@tiptap/extensions";
import { EditorContent, useEditor, useEditorState } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { ArrowUp } from "lucide-react";
import { useLayoutEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { PageMention } from "../extensions/nodes";
import { createSuggestionStore, Suggestions } from "../extensions/suggestions";
import { useSuggestionSources } from "../hooks/use-suggestion-sources";

import { SuggestionMenu } from "./suggestion-menu";

interface CommentEditorProps {
  pageId: string;
  placeholder: string;
  /** For changing a comment. */
  initial?: JSONContent;
  submitLabel: string;
  autoFocus?: boolean;
  /** Resolves once the comment is saved, which empties the field. */
  onSubmit: (body: JSONContent) => Promise<unknown>;
  onCancel?: () => void;
  className?: string;
}

/** Writing a comment: text with bold, italic, links, and @ for people and pages. Enter sends it,
 *  Shift+Enter starts a new line. */
export function CommentEditor({
  pageId,
  placeholder,
  initial,
  submitLabel,
  autoFocus = false,
  onSubmit,
  onCancel,
  className,
}: CommentEditorProps) {
  const [store] = useState(createSuggestionStore);
  const [sending, setSending] = useState(false);
  const all = useSuggestionSources(pageId);
  const sources = useMemo(() => all.filter(({ char }) => char === "@"), [all]);
  // The keyboard shortcut is made once; it calls what is current.
  const submitRef = useRef<() => void>(() => undefined);
  const cancelRef = useRef(onCancel);

  const extensions = useMemo(
    () => [
      StarterKit.configure({
        heading: false,
        bulletList: false,
        orderedList: false,
        listItem: false,
        listKeymap: false,
        blockquote: false,
        codeBlock: false,
        horizontalRule: false,
        underline: false,
        dropcursor: false,
        gapcursor: false,
        trailingNode: false,
        link: {
          openOnClick: false,
          defaultProtocol: "https",
          HTMLAttributes: { rel: "noopener noreferrer nofollow", target: "_blank" },
        },
      }),
      Mention.configure({
        renderHTML: ({ node }) => [
          "span",
          { "data-type": "mention" },
          `@${String(node.attrs.label)}`,
        ],
        renderText: ({ node }) => `@${String(node.attrs.label)}`,
      }),
      PageMention,
      Placeholder.configure({ placeholder }),
      Suggestions.configure({ sources, store }),
      // Before the keys that split paragraphs. The menu of suggestions keeps its keys.
      Extension.create({
        name: "sendComment",
        priority: 1000,
        addKeyboardShortcuts: () => ({
          Enter: () => {
            if (store.getState().items.length > 0) return false;
            submitRef.current();
            return true;
          },
          Escape: () => {
            if (store.getState().items.length > 0 || !cancelRef.current) return false;
            cancelRef.current();
            return true;
          },
        }),
      }),
    ],
    [placeholder, sources, store],
  );
  const editor = useEditor(
    {
      extensions,
      content: initial ?? "",
      autofocus: autoFocus ? "end" : false,
      immediatelyRender: false,
      editorProps: {
        attributes: {
          class: "comment-text max-h-60 min-h-6 overflow-y-auto text-sm outline-none",
          "aria-label": placeholder,
          role: "textbox",
          "aria-multiline": "true",
        },
      },
    },
    [extensions],
  );
  const isEmpty = useEditorState({
    editor,
    selector: ({ editor: current }) => !current || current.getText().trim() === "",
  });

  useLayoutEffect(() => {
    cancelRef.current = onCancel;
    submitRef.current = () => {
      if (!editor || sending || editor.getText().trim() === "") return;
      setSending(true);
      onSubmit(editor.getJSON())
        .then(() => editor.commands.clearContent(true))
        .catch(() => undefined)
        .finally(() => setSending(false));
    };
  });

  return (
    <div className={cn("flex items-end gap-2", className)}>
      <EditorContent editor={editor} className="min-w-0 flex-1 py-1" />
      {onCancel && (
        <Button type="button" variant="ghost" size="sm" className="h-7" onClick={onCancel}>
          Cancel
        </Button>
      )}
      <Button
        type="button"
        size="icon-sm"
        className="size-7 shrink-0 rounded-full"
        aria-label={submitLabel}
        title={submitLabel}
        disabled={isEmpty || sending}
        onClick={() => submitRef.current()}
      >
        <ArrowUp />
      </Button>
      {editor && <SuggestionMenu editor={editor} store={store} />}
    </div>
  );
}
