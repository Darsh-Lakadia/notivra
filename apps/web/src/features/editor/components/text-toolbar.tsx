"use client";

import { type Editor, useEditorState } from "@tiptap/react";
import { BubbleMenu } from "@tiptap/react/menus";
import {
  Baseline,
  Bold,
  ChevronDown,
  Code,
  Italic,
  Link2,
  Link2Off,
  type LucideIcon,
  MessageSquareText,
  Strikethrough,
  Underline,
} from "lucide-react";
import { type ReactNode, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

import { startInlineComment } from "../comments";
import { getActiveBlock, TEXT_BLOCKS } from "../utils/block-types";

import { ColorMenuItems } from "./color-menu-items";

const MARKS: { name: string; label: string; keys: string; Icon: LucideIcon }[] = [
  { name: "bold", label: "Bold", keys: "Mod+B", Icon: Bold },
  { name: "italic", label: "Italic", keys: "Mod+I", Icon: Italic },
  { name: "underline", label: "Underline", keys: "Mod+U", Icon: Underline },
  { name: "strike", label: "Strikethrough", keys: "Mod+Shift+S", Icon: Strikethrough },
  { name: "code", label: "Code", keys: "Mod+E", Icon: Code },
];

/** Formatting for selected text. */
export function TextToolbar({ editor }: { editor: Editor }) {
  const [editsLink, setEditsLink] = useState(false);

  return (
    <BubbleMenu
      editor={editor}
      role="toolbar"
      aria-label="Formatting"
      updateDelay={100}
      options={{ placement: "top-start", offset: 8, onHide: () => setEditsLink(false) }}
      shouldShow={({ editor: { isEditable, state }, element }) => {
        const { empty, $from, from, to } = state.selection;
        const hasText = !empty && state.doc.textBetween(from, to, " ", " ").trim() !== "";
        const isOpen = element.contains(document.activeElement);
        return (
          isEditable && hasText && !$from.parent.type.spec.code && (editor.isFocused || isOpen)
        );
      }}
      className="z-40 flex items-center gap-0.5 rounded-lg bg-popover p-1 text-popover-foreground shadow-md ring-1 ring-foreground/10"
    >
      {editsLink ? (
        <LinkField editor={editor} onClose={() => setEditsLink(false)} />
      ) : (
        <Buttons editor={editor} onEditLink={() => setEditsLink(true)} />
      )}
    </BubbleMenu>
  );
}

function Buttons({ editor, onEditLink }: { editor: Editor; onEditLink: () => void }) {
  const { block, marks, hasLink } = useEditorState({
    editor,
    selector: ({ editor: current }) => ({
      block: getActiveBlock((name, attributes) => current.isActive(name, attributes)).id,
      marks: MARKS.filter(({ name }) => current.isActive(name)).map(({ name }) => name),
      hasLink: current.isActive("link"),
    }),
  });
  const refocus = (event: Event) => {
    event.preventDefault();
    editor.commands.focus();
  };

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="sm">
            {TEXT_BLOCKS.find(({ id }) => id === block)?.label}
            <ChevronDown className="text-muted-foreground" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-48" onCloseAutoFocus={refocus}>
          {TEXT_BLOCKS.map(({ id, label, Icon, apply }) => (
            <DropdownMenuItem
              key={id}
              aria-current={id === block || undefined}
              className="aria-[current]:font-medium"
              onSelect={() => apply(editor.chain()).run()}
            >
              <Icon />
              {label}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      <Divider />
      {MARKS.map(({ name, label, keys, Icon }) => (
        <ToolbarButton
          key={name}
          label={label}
          title={`${label} (${formatKeys(keys)})`}
          pressed={marks.includes(name)}
          onClick={() => editor.chain().focus().toggleMark(name).run()}
        >
          <Icon />
        </ToolbarButton>
      ))}
      <ToolbarButton label="Link" title="Link" pressed={hasLink} onClick={onEditLink}>
        <Link2 />
      </ToolbarButton>
      <ToolbarButton
        label="Comment"
        title="Comment"
        pressed={false}
        onClick={() => startInlineComment(editor)}
      >
        <MessageSquareText />
      </ToolbarButton>
      <Divider />
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label="Color" title="Color">
            <Baseline />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent className="max-h-80 w-48" onCloseAutoFocus={refocus}>
          <ColorMenuItems apply={(change) => change(editor.chain()).run()} />
        </DropdownMenuContent>
      </DropdownMenu>
    </>
  );
}

function LinkField({ editor, onClose }: { editor: Editor; onClose: () => void }) {
  const current = (editor.getAttributes("link").href as string | undefined) ?? "";
  const [isInvalid, setIsInvalid] = useState(false);

  const save = (value: string) => {
    const chain = editor.chain().focus().extendMarkRange("link");
    const address = value.trim();
    if (!address) chain.unsetLink().run();
    else if (!chain.setLink({ href: withProtocol(address) }).run()) return setIsInvalid(true);
    onClose();
  };

  return (
    <form
      className="flex items-center gap-0.5"
      onSubmit={(event) => {
        event.preventDefault();
        save(new FormData(event.currentTarget).get("address") as string);
      }}
    >
      <input
        name="address"
        autoFocus
        aria-label="Address"
        aria-invalid={isInvalid}
        placeholder="Paste a link"
        defaultValue={current}
        onKeyDown={(event) => {
          if (event.key !== "Escape") return;
          event.stopPropagation();
          editor.commands.focus();
          onClose();
        }}
        className="h-7 w-60 rounded-md bg-transparent px-2 text-sm outline-none aria-invalid:text-destructive"
      />
      <Button type="submit" size="sm">
        Apply
      </Button>
      {current && (
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label="Remove link"
          onClick={() => save("")}
        >
          <Link2Off />
        </Button>
      )}
    </form>
  );
}

const withProtocol = (address: string) =>
  /^([a-z][a-z\d+.-]*:|[/#])/i.test(address) ? address : `https://${address}`;

const isMac = () => navigator.platform.startsWith("Mac");

/** "Mod+Shift+S" as it is written on this keyboard. */
export const formatKeys = (keys: string) =>
  isMac()
    ? keys.replace("Mod", "⌘").replace("Shift", "⇧").replace("Alt", "⌥").replaceAll("+", "")
    : keys.replace("Mod", "Ctrl");

function Divider() {
  return <span aria-hidden className="mx-0.5 h-5 w-px bg-border" />;
}

interface ToolbarButtonProps {
  label: string;
  title: string;
  pressed: boolean;
  onClick: () => void;
  children: ReactNode;
}

function ToolbarButton({ label, title, pressed, onClick, children }: ToolbarButtonProps) {
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={label}
      title={title}
      aria-pressed={pressed}
      className={cn(pressed && "bg-accent text-primary")}
      // Keeps the text selected.
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
    >
      {children}
    </Button>
  );
}
