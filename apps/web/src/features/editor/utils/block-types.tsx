import type { ChainedCommands, Command } from "@tiptap/core";
import { Fragment } from "@tiptap/pm/model";
import { TextSelection } from "@tiptap/pm/state";
import {
  Heading1,
  Heading2,
  Heading3,
  Lightbulb,
  List,
  ListChecks,
  ListCollapse,
  ImageIcon,
  ListOrdered,
  type LucideIcon,
  Minus,
  Pilcrow,
  Quote,
  SquareCode,
  Table,
  Video,
} from "lucide-react";

import { requestPicker } from "./insert-files";

export interface BlockType {
  id: string;
  label: string;
  Icon: LucideIcon;
  /** Other words that people may search for. */
  keywords: string;
  /** What to type at the start of a line to get it. */
  markdown?: string;
  isActive: (is: (name: string, attributes?: Record<string, unknown>) => boolean) => boolean;
  apply: (chain: ChainedCommands) => ChainedCommands;
}

/** The visible line of a toggle becomes a paragraph, followed by what was hidden. */
const openToggle: Command = ({ tr }) => {
  const { $from } = tr.selection;
  const { paragraph } = tr.doc.type.schema.nodes;
  const hidden = $from.node(-1).lastChild?.content;
  if (!paragraph || !hidden) return false;
  const start = $from.before(-1);
  const isEmpty = hidden.childCount === 1 && hidden.firstChild?.content.size === 0;
  const line = Fragment.from(paragraph.create(null, $from.parent.content));
  tr.replaceWith(start, $from.after(-1), isEmpty ? line : line.append(hidden));
  tr.setSelection(TextSelection.create(tr.doc, start + 1 + $from.parentOffset));
  return true;
};

const CONTAINERS = ["callout", "detailsContent", "tableCell", "tableHeader"];

/** A paragraph, as the start for all other blocks. A line inside a box or a table stays there. */
const makePlain = (chain: ChainedCommands) =>
  chain.command(({ state, commands }) => {
    const { $from } = state.selection;
    if ($from.parent.type.name === "detailsSummary") return commands.command(openToggle);
    // At the top when a whole block is selected.
    const container = $from.depth > 0 ? $from.node(-1).type.name : "doc";
    // The first line of a callout stands for all of it.
    const isCallout = container === "callout" && $from.index(-1) === 0;
    const stays = CONTAINERS.includes(container) && !isCallout;
    if (!stays) return commands.clearNodes();
    // For something that is a paragraph already, this command would take it out of its box.
    return $from.parent.type.name === "paragraph" || commands.setParagraph();
  });

/** The line becomes the part that is always visible. */
const makeToggle: Command = ({ tr }) => {
  const { $from } = tr.selection;
  const { details, detailsSummary, detailsContent, paragraph } = tr.doc.type.schema.nodes;
  if (!$from.parent.isTextblock || !details || !detailsSummary || !detailsContent || !paragraph) {
    return false;
  }
  const start = $from.before();
  const toggle = details.create(null, [
    detailsSummary.create(null, $from.parent.content),
    detailsContent.create(null, paragraph.create()),
  ]);
  tr.replaceWith(start, $from.after(), toggle);
  tr.setSelection(TextSelection.create(tr.doc, start + 2 + $from.parentOffset));
  return true;
};

const heading = (level: 1 | 2 | 3, Icon: LucideIcon, keywords: string): BlockType => ({
  id: `heading${level}`,
  label: `Heading ${level}`,
  Icon,
  keywords,
  markdown: "#".repeat(level),
  isActive: (is) => is("heading", { level }),
  apply: (chain) => makePlain(chain).setNode("heading", { level }),
});

/** Blocks with text. Each can be turned into any other. */
export const TEXT_BLOCKS: BlockType[] = [
  {
    id: "paragraph",
    label: "Text",
    Icon: Pilcrow,
    keywords: "paragraph plain",
    // Also the case inside most others, so look for this one last.
    isActive: (is) => is("paragraph"),
    apply: (chain) => makePlain(chain),
  },
  heading(1, Heading1, "title h1 big"),
  heading(2, Heading2, "h2 medium"),
  heading(3, Heading3, "h3 small"),
  {
    id: "bulletList",
    label: "Bulleted list",
    Icon: List,
    keywords: "unordered points",
    markdown: "-",
    isActive: (is) => is("bulletList"),
    apply: (chain) => makePlain(chain).toggleBulletList(),
  },
  {
    id: "orderedList",
    label: "Numbered list",
    Icon: ListOrdered,
    keywords: "ordered",
    markdown: "1.",
    isActive: (is) => is("orderedList"),
    apply: (chain) => makePlain(chain).toggleOrderedList(),
  },
  {
    id: "taskList",
    label: "To-do list",
    Icon: ListChecks,
    keywords: "task checkbox check",
    markdown: "[ ]",
    isActive: (is) => is("taskList"),
    apply: (chain) => makePlain(chain).toggleTaskList(),
  },
  {
    id: "details",
    label: "Toggle",
    Icon: ListCollapse,
    keywords: "collapse fold details hide",
    isActive: (is) => is("details"),
    apply: (chain) => makePlain(chain).command(makeToggle),
  },
  {
    id: "blockquote",
    label: "Quote",
    Icon: Quote,
    keywords: "blockquote cite",
    markdown: ">",
    isActive: (is) => is("blockquote"),
    apply: (chain) => makePlain(chain).setBlockquote(),
  },
  {
    id: "callout",
    label: "Callout",
    Icon: Lightbulb,
    keywords: "note box info warning tip",
    markdown: "!!",
    isActive: (is) => is("callout"),
    apply: (chain) => makePlain(chain).setCallout(),
  },
  {
    id: "codeBlock",
    label: "Code",
    Icon: SquareCode,
    keywords: "program snippet pre",
    markdown: "```",
    isActive: (is) => is("codeBlock"),
    apply: (chain) => makePlain(chain).setCodeBlock(),
  },
];

/** Blocks that are inserted and have no text of their own. */
export const OTHER_BLOCKS: BlockType[] = [
  {
    id: "horizontalRule",
    label: "Divider",
    Icon: Minus,
    keywords: "line separator horizontal rule",
    markdown: "---",
    isActive: (is) => is("horizontalRule"),
    apply: (chain) => chain.setHorizontalRule(),
  },
  {
    id: "table",
    label: "Table",
    Icon: Table,
    keywords: "grid rows columns",
    isActive: (is) => is("table"),
    apply: (chain) => chain.insertTable({ rows: 3, cols: 3, withHeaderRow: true }),
  },
  {
    id: "image",
    label: "Image",
    Icon: ImageIcon,
    keywords: "picture photo upload",
    isActive: (is) => is("image"),
    apply: (chain) => {
      requestPicker();
      return chain.insertContent({ type: "image" });
    },
  },
  {
    id: "video",
    label: "Video",
    Icon: Video,
    keywords: "movie clip upload",
    isActive: (is) => is("video"),
    apply: (chain) => {
      requestPicker();
      return chain.insertContent({ type: "video" });
    },
  },
];

export const matches = (block: BlockType, query: string) =>
  `${block.label} ${block.keywords}`.toLowerCase().includes(query.trim().toLowerCase());

/** The innermost type that has a meaning of its own: a heading in a callout is a heading. */
export function getActiveBlock(
  is: (name: string, attributes?: Record<string, unknown>) => boolean,
): BlockType {
  const [text, ...others] = TEXT_BLOCKS as [BlockType, ...BlockType[]];
  return others.find((block) => block.isActive(is)) ?? text;
}
