"use client";

import { EmojiPicker as Picker } from "frimousse";
import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

interface EmojiPickerProps {
  /** The button that opens the picker. */
  children: ReactNode;
  onSelect: (emoji: string) => void;
  /** Shows a "Remove" button. */
  onRemove?: (() => void) | undefined;
  /** Shows an "Upload" button, for an image instead of an emoji. */
  onUpload?: (() => void) | undefined;
}

export function EmojiPicker({ children, onSelect, onRemove, onUpload }: EmojiPickerProps) {
  const [open, setOpen] = useState(false);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent align="start" className="w-fit overflow-hidden p-0">
        <Picker.Root
          emojibaseUrl="/emoji"
          className="flex h-80 w-fit flex-col"
          onEmojiSelect={({ emoji }) => {
            onSelect(emoji);
            setOpen(false);
          }}
        >
          <div className="flex items-center gap-1 p-2">
            <Picker.Search
              aria-label="Search emoji"
              placeholder="Search"
              className="h-8 min-w-0 flex-1 appearance-none rounded-md border border-input bg-transparent px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/40"
            />
            {onUpload && (
              <Button
                variant="ghost"
                onClick={() => {
                  setOpen(false);
                  onUpload();
                }}
              >
                Upload
              </Button>
            )}
            {onRemove && (
              <Button
                variant="ghost"
                onClick={() => {
                  onRemove();
                  setOpen(false);
                }}
              >
                Remove
              </Button>
            )}
          </div>
          <Picker.Viewport className="relative flex-1 outline-none">
            <Picker.Loading className="absolute inset-0 grid place-items-center text-sm text-muted-foreground">
              Loading…
            </Picker.Loading>
            <Picker.Empty className="absolute inset-0 grid place-items-center text-sm text-muted-foreground">
              No emoji found
            </Picker.Empty>
            <Picker.List
              className="pb-1.5 select-none"
              components={{
                CategoryHeader: ({ category, ...props }) => (
                  <div
                    className="bg-popover px-3 pt-2 pb-1 text-xs font-medium text-muted-foreground"
                    {...props}
                  >
                    {category.label}
                  </div>
                ),
                Row: ({ children: row, ...props }) => (
                  <div className="px-1.5" {...props}>
                    {row}
                  </div>
                ),
                Emoji: ({ emoji, ...props }) => (
                  <button
                    type="button"
                    className="flex size-8 items-center justify-center rounded-md text-lg data-active:bg-accent"
                    {...props}
                  >
                    {emoji.emoji}
                  </button>
                ),
              }}
            />
          </Picker.Viewport>
        </Picker.Root>
      </PopoverContent>
    </Popover>
  );
}
