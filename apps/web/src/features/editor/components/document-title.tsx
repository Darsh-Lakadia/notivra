"use client";

import { useEffect, useRef } from "react";

import { titleOf, usePage, useShowTitle } from "@/features/pages";

import { useSharedText } from "../hooks/use-shared-text";
import { startWriting } from "../utils/blocks";

import { useDocumentSession } from "./document-session";

const MAX_LENGTH = 2000;

export function DocumentTitle({ pageId }: { pageId: string }) {
  const page = usePage(pageId);
  const showTitle = useShowTitle(pageId);
  const { connection, state, editable, editorRef, goesOnRef } = useDocumentSession();
  const field = useRef<HTMLTextAreaElement>(null);
  const { value, change } = useSharedText(state.ready ? connection!.title : null, field);

  // The sidebar and the breadcrumbs follow while someone types, here or elsewhere.
  useEffect(() => {
    if (value !== null) showTitle(value);
  }, [value, showTitle]);

  // A page without a title is most likely new.
  const isNew = useRef(page.title === "");
  useEffect(() => {
    if (!state.ready) return;
    if (isNew.current) field.current?.focus();
    isNew.current = false;
  }, [state.ready]);

  if (!editable) {
    return (
      <h1 className="text-4xl leading-tight font-bold wrap-break-word">
        {titleOf({ title: value ?? page.title })}
      </h1>
    );
  }
  return (
    <h1>
      <textarea
        ref={field}
        rows={1}
        aria-label="Title"
        placeholder="Untitled"
        maxLength={MAX_LENGTH}
        readOnly={value === null}
        value={value ?? page.title}
        // Titles have one line, also when several are pasted.
        onChange={(event) => change(event.target.value.replace(/\s*\n\s*/g, " "))}
        onKeyDown={(event) => {
          const { selectionEnd, value: text } = event.currentTarget;
          const leaves =
            event.key === "Enter" || (event.key === "ArrowDown" && selectionEnd === text.length);
          if (!leaves || event.nativeEvent.isComposing) return;
          event.preventDefault();
          if (editorRef.current) startWriting(editorRef.current);
          else goesOnRef.current = true;
        }}
        className="block field-sizing-content w-full resize-none bg-transparent text-4xl leading-tight font-bold outline-none placeholder:text-muted-foreground/50"
      />
    </h1>
  );
}
