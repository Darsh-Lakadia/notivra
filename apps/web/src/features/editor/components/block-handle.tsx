"use client";

import { DragHandle } from "@tiptap/extension-drag-handle-react";
import type { ChainedCommands, Editor } from "@tiptap/react";
import { Copy, GripVertical, PaintRoller, Plus, RefreshCcw, Trash2 } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

import { TEXT_BLOCKS } from "../utils/block-types";
import { type Block, deleteBlock, duplicateBlock, selectBlock } from "../utils/blocks";

import { ColorMenuItems } from "./color-menu-items";

// Outside of the component: a new object each time would set up the plugin again.
const NESTED = { edgeDetection: { threshold: 16 } };
const POSITION = { placement: "left-start", strategy: "absolute" } as const;

/** Appears next to the block under the pointer, to drag it or to change it. */
export function BlockHandle({ editor }: { editor: Editor }) {
  const block = useRef<Block | null>(null);
  const [open, setOpen] = useState(false);

  const toggleMenu = (next: boolean) => {
    setOpen(next);
    // While the menu is open, the handle stays where it is.
    editor.view.dispatch(editor.state.tr.setMeta("lockDragHandle", next));
  };
  const onBlock = (act: (block: Block) => void) => {
    if (block.current) act(block.current);
  };
  const change = (apply: (chain: ChainedCommands) => ChainedCommands) =>
    onBlock((current) => apply(selectBlock(editor.chain().focus(), current)).run());

  return (
    <DragHandle
      editor={editor}
      nested={NESTED}
      computePositionConfig={POSITION}
      onNodeChange={({ node, pos }) => {
        block.current = node && { node, position: pos };
      }}
      className="block-handle"
    >
      <Button
        variant="ghost"
        size="icon-xs"
        tabIndex={-1}
        aria-label="Add a block below"
        title="Add a block below"
        className="text-muted-foreground"
        onClick={() => onBlock((current) => addBelow(editor, current))}
      >
        <Plus />
      </Button>
      <DropdownMenu open={open} onOpenChange={toggleMenu}>
        {/* Only the place for the menu. A real trigger would open it before a drag can start. */}
        <DropdownMenuTrigger asChild>
          <span aria-hidden className="pointer-events-none h-6" />
        </DropdownMenuTrigger>
        <DropdownMenuContent
          side="left"
          align="start"
          className="w-48"
          onCloseAutoFocus={(event) => event.preventDefault()}
        >
          <DropdownMenuSub>
            <DropdownMenuSubTrigger>
              <RefreshCcw />
              Turn into
            </DropdownMenuSubTrigger>
            <DropdownMenuSubContent className="w-44">
              {TEXT_BLOCKS.map(({ id, label, Icon, apply }) => (
                <DropdownMenuItem key={id} onSelect={() => change(apply)}>
                  <Icon />
                  {label}
                </DropdownMenuItem>
              ))}
            </DropdownMenuSubContent>
          </DropdownMenuSub>
          <DropdownMenuSub>
            <DropdownMenuSubTrigger>
              <PaintRoller />
              Color
            </DropdownMenuSubTrigger>
            <DropdownMenuSubContent className="max-h-80 w-48">
              <ColorMenuItems apply={change} />
            </DropdownMenuSubContent>
          </DropdownMenuSub>
          <DropdownMenuItem
            onSelect={() => onBlock(({ position }) => duplicateBlock(editor, position))}
          >
            <Copy />
            Duplicate
          </DropdownMenuItem>
          <DropdownMenuItem
            variant="destructive"
            onSelect={() => onBlock(({ position }) => deleteBlock(editor, position))}
          >
            <Trash2 />
            Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Button
        variant="ghost"
        size="icon-xs"
        tabIndex={-1}
        aria-label="Block actions"
        aria-haspopup="menu"
        aria-expanded={open}
        title="Drag to move, click for more"
        className="w-5 cursor-grab! text-muted-foreground active:cursor-grabbing!"
        onClick={() => toggleMenu(!open)}
        asChild
      >
        {/* Firefox does not drag buttons. */}
        <span role="button">
          <GripVertical />
        </span>
      </Button>
    </DragHandle>
  );
}

const ITEMS = ["listItem", "taskItem"];

/** An empty line, or an empty item in a list, with the menu of blocks open. */
function addBelow(editor: Editor, { node, position }: Block): void {
  const end = position + node.nodeSize;
  const isEmptyLine = node.type.name === "paragraph" && node.childCount === 0;
  const type = ITEMS.includes(node.type.name) ? node.type.name : "paragraph";
  const chain = editor.chain();
  if (isEmptyLine) chain.setTextSelection(position + 1);
  else {
    const line = { type: "paragraph" };
    chain
      .insertContentAt(end, type === "paragraph" ? line : { type, content: [line] })
      .setTextSelection(end + (type === "paragraph" ? 1 : 2));
  }
  chain.focus().insertContent("/").run();
}
