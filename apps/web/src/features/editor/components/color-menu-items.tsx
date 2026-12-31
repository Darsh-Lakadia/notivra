"use client";

import type { ChainedCommands } from "@tiptap/react";

import {
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
} from "@/components/ui/dropdown-menu";

import { type Color, COLORS } from "../extensions/colors";

type Change = (chain: ChainedCommands) => ChainedCommands;

const nameOf = (color: Color) => color.charAt(0).toUpperCase() + color.slice(1);

/** Text colors and backgrounds. `apply` decides which text they are for. */
export function ColorMenuItems({ apply }: { apply: (change: Change) => void }) {
  const set = (mark: "textColor" | "highlight", color: Color | null) =>
    apply((chain) => (color ? chain.setMark(mark, { color }) : chain.unsetMark(mark)));

  return (
    <>
      <DropdownMenuGroup>
        <DropdownMenuLabel>Text</DropdownMenuLabel>
        <DropdownMenuItem onSelect={() => set("textColor", null)}>
          <Sample />
          Default
        </DropdownMenuItem>
        {COLORS.map((color) => (
          <DropdownMenuItem key={color} onSelect={() => set("textColor", color)}>
            <Sample text={color} />
            {nameOf(color)}
          </DropdownMenuItem>
        ))}
      </DropdownMenuGroup>
      <DropdownMenuGroup>
        <DropdownMenuLabel>Background</DropdownMenuLabel>
        <DropdownMenuItem onSelect={() => set("highlight", null)}>
          <Sample />
          None
        </DropdownMenuItem>
        {COLORS.map((color) => (
          <DropdownMenuItem key={color} onSelect={() => set("highlight", color)}>
            <Sample background={color} />
            {nameOf(color)} background
          </DropdownMenuItem>
        ))}
      </DropdownMenuGroup>
    </>
  );
}

function Sample({ text, background }: { text?: Color; background?: Color }) {
  return (
    <span
      aria-hidden
      data-color={text}
      data-highlight={background}
      className="grid size-5 place-items-center rounded-sm text-sm font-medium ring-1 ring-foreground/10"
    >
      A
    </span>
  );
}
