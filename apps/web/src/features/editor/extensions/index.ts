import { type Extensions, mergeAttributes } from "@tiptap/core";
import { Collaboration } from "@tiptap/extension-collaboration";
import { Details, DetailsContent, DetailsSummary } from "@tiptap/extension-details";
import { TaskItem, TaskList } from "@tiptap/extension-list";
import { Mention } from "@tiptap/extension-mention";
import { TableKit } from "@tiptap/extension-table";
import { Placeholder } from "@tiptap/extensions";
import { Markdown } from "@tiptap/markdown";
import { StarterKit } from "@tiptap/starter-kit";
import type * as Y from "yjs";

import { BlockShortcuts } from "./block-shortcuts";
import { Highlight, TextColor } from "./colors";
import { CommentMark } from "./comment";
import { MarkdownPaste } from "./markdown-paste";
import { MEDIA_NODES } from "./media";
import { Callout, CodeBlock, DatabaseBlock, PageLink, PageMention } from "./nodes";

const PLACEHOLDERS: Partial<Record<string, string>> = {
  detailsSummary: "Toggle",
  paragraph: "Write something, or type “/” for blocks",
};

/** Everything that the content of a page can consist of. */
export const schemaExtensions: Extensions = [
  StarterKit.configure({
    // Collaboration brings its own, which leaves the changes of other people alone.
    undoRedo: false,
    codeBlock: false,
    // It would change every page that is only looked at.
    trailingNode: false,
    heading: { levels: [1, 2, 3] },
    link: {
      defaultProtocol: "https",
      openOnClick: true,
      HTMLAttributes: { rel: "noopener noreferrer nofollow", target: "_blank" },
    },
    dropcursor: { color: "var(--ring)", width: 3 },
  }),
  TaskList,
  TaskItem.configure({ nested: true }),
  Details.configure({
    persist: false,
    HTMLAttributes: { class: "toggle" },
    renderToggleButton: ({ element, isOpen }) => {
      element.setAttribute("aria-label", isOpen ? "Close toggle" : "Open toggle");
      element.setAttribute("aria-expanded", String(isOpen));
    },
  }).extend({
    renderMarkdown: (node, helpers) => helpers.renderChildren(node.content ?? [], "\n\n"),
  }),
  DetailsSummary.extend({
    renderMarkdown: (node, helpers) => `**${helpers.renderChildren(node.content ?? [])}**`,
  }),
  DetailsContent.extend({
    renderMarkdown: (node, helpers) => helpers.renderChildren(node.content ?? [], "\n\n"),
  }),
  TableKit.configure({ table: { resizable: true, cellMinWidth: 120 } }),
  CodeBlock,
  Callout,
  PageLink,
  PageMention,
  DatabaseBlock,
  Mention.extend({
    renderMarkdown: (node) => `@${String(node.attrs?.label)}`,
  }).configure({
    renderHTML: ({ options, node }) => [
      "span",
      mergeAttributes(options.HTMLAttributes),
      `@${String(node.attrs.label)}`,
    ],
    renderText: ({ node }) => `@${String(node.attrs.label)}`,
  }),
  ...MEDIA_NODES,
  TextColor,
  Highlight,
  CommentMark,
];

/** What people can do with the content. */
export const editingExtensions = (document: Y.Doc): Extensions => [
  Collaboration.configure({ document, field: "default" }),
  Markdown,
  MarkdownPaste,
  BlockShortcuts,
  Placeholder.configure({
    includeChildren: true,
    showOnlyCurrent: true,
    placeholder: ({ node }) =>
      node.type.name === "heading"
        ? `Heading ${String(node.attrs.level)}`
        : (PLACEHOLDERS[node.type.name] ?? ""),
  }),
];
