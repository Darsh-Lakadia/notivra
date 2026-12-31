"use client";

import { findParentNode } from "@tiptap/core";
import type { ChainedCommands, Editor } from "@tiptap/react";
import { BubbleMenu } from "@tiptap/react/menus";
import {
  ArrowDownToLine,
  ArrowLeftToLine,
  ArrowRightToLine,
  ArrowUpToLine,
  ChevronDown,
  type LucideIcon,
  PanelLeft,
  PanelTop,
  Rows3,
  Trash2,
} from "lucide-react";
import { Fragment } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

interface Action {
  label: string;
  Icon: LucideIcon;
  run: (chain: ChainedCommands) => ChainedCommands;
}

const GROUPS: Action[][] = [
  [
    { label: "Insert row above", Icon: ArrowUpToLine, run: (chain) => chain.addRowBefore() },
    { label: "Insert row below", Icon: ArrowDownToLine, run: (chain) => chain.addRowAfter() },
    {
      label: "Insert column left",
      Icon: ArrowLeftToLine,
      run: (chain) => chain.addColumnBefore(),
    },
    {
      label: "Insert column right",
      Icon: ArrowRightToLine,
      run: (chain) => chain.addColumnAfter(),
    },
  ],
  [
    { label: "Header row", Icon: PanelTop, run: (chain) => chain.toggleHeaderRow() },
    { label: "Header column", Icon: PanelLeft, run: (chain) => chain.toggleHeaderColumn() },
  ],
  [
    { label: "Delete row", Icon: Trash2, run: (chain) => chain.deleteRow() },
    { label: "Delete column", Icon: Trash2, run: (chain) => chain.deleteColumn() },
    { label: "Delete table", Icon: Trash2, run: (chain) => chain.deleteTable() },
  ],
];

const findTable = findParentNode((node) => node.type.name === "table");

/** Sits on top of the table that the cursor is in. */
export function TableMenu({ editor }: { editor: Editor }) {
  return (
    <BubbleMenu
      editor={editor}
      pluginKey="tableMenu"
      updateDelay={0}
      options={{ placement: "top-end", offset: 4 }}
      shouldShow={({ editor: { isEditable, state } }) =>
        isEditable && state.selection.empty && findTable(state.selection) !== undefined
      }
      getReferencedVirtualElement={() => {
        const table = findTable(editor.state.selection);
        const element = table && editor.view.nodeDOM(table.pos);
        return element instanceof HTMLElement
          ? { getBoundingClientRect: () => element.getBoundingClientRect() }
          : null;
      }}
      className="z-30"
    >
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" size="xs">
            <Rows3 />
            Table
            <ChevronDown />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent
          align="end"
          className="w-52"
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            editor.commands.focus();
          }}
        >
          {GROUPS.map((actions, index) => (
            <Fragment key={actions[0]!.label}>
              {index > 0 && <DropdownMenuSeparator />}
              {actions.map(({ label, Icon, run }) => (
                <DropdownMenuItem
                  key={label}
                  variant={Icon === Trash2 ? "destructive" : "default"}
                  onSelect={() => run(editor.chain().focus()).run()}
                >
                  <Icon />
                  {label}
                </DropdownMenuItem>
              ))}
            </Fragment>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </BubbleMenu>
  );
}
