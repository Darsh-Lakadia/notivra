"use client";

import type { Editor } from "@tiptap/react";
import { Fragment, useEffect, useId, useRef } from "react";

import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

import type { SuggestionStore } from "../extensions/suggestions";

/** The menu for "/" and "@". The cursor stays in the text, and the arrow keys work from there. */
export function SuggestionMenu({ editor, store }: { editor: Editor; store: SuggestionStore }) {
  const { items, selected, anchor, choose } = store();
  const id = useId();
  const open = items.length > 0;
  const list = useRef<HTMLDivElement>(null);
  const optionId = (index: number) => `${id}-${index}`;

  // Tells screen readers about the menu, which never gets the focus.
  const activeId = open ? optionId(selected) : null;
  useEffect(() => {
    if (!activeId) return;
    // Only now: the editor has no element until it is on the page.
    const { dom } = editor.view;
    dom.setAttribute("aria-controls", id);
    dom.setAttribute("aria-activedescendant", activeId);
    return () => {
      dom.removeAttribute("aria-controls");
      dom.removeAttribute("aria-activedescendant");
    };
  }, [editor, id, activeId]);

  useEffect(() => {
    list.current?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" });
  }, [selected, items]);

  return (
    <Popover open={open}>
      <PopoverAnchor virtualRef={anchor} />
      <PopoverContent
        ref={list}
        id={id}
        role="listbox"
        aria-label="Suggestions"
        align="start"
        collisionPadding={8}
        onOpenAutoFocus={(event) => event.preventDefault()}
        onCloseAutoFocus={(event) => event.preventDefault()}
        className="block max-h-[min(20rem,var(--radix-popover-content-available-height))] overflow-y-auto p-1"
      >
        {items.map((item, index) => (
          <Fragment key={item.id}>
            {item.group !== items[index - 1]?.group && (
              <p className="px-2 pt-2 pb-1 text-xs font-medium text-muted-foreground">
                {item.group}
              </p>
            )}
            <div
              id={optionId(index)}
              role="option"
              aria-selected={index === selected}
              className={cn(
                "flex h-8 cursor-default items-center gap-2 rounded-md px-2 text-sm [&_svg]:size-4 [&_svg]:shrink-0",
                index === selected && "bg-accent",
              )}
              // Not a click, which would move the cursor out of the text first.
              onMouseDown={(event) => {
                event.preventDefault();
                choose(item);
              }}
              onMouseMove={() => index !== selected && store.setState({ selected: index })}
            >
              {item.icon}
              <span className="truncate">{item.label}</span>
              {item.hint && (
                <span className="ml-auto max-w-2/5 shrink-0 truncate text-xs text-muted-foreground">
                  {item.hint}
                </span>
              )}
            </div>
          </Fragment>
        ))}
      </PopoverContent>
    </Popover>
  );
}
