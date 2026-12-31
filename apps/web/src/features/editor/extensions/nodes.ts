import { mergeAttributes, Node, wrappingInputRule } from "@tiptap/core";
import { CodeBlockLowlight } from "@tiptap/extension-code-block-lowlight";
import { ReactNodeViewRenderer } from "@tiptap/react";
import { common, createLowlight } from "lowlight";

import { CalloutView } from "../components/callout-view";
import { CodeBlockView } from "../components/code-block-view";
import { DatabaseBlockView } from "../components/database-block-view";
import { PageLinkView, PageMentionView } from "../components/page-link-view";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    callout: { setCallout: () => ReturnType };
  }
}

export const DEFAULT_CALLOUT_ICON = "💡";

/** A box with an icon, around any blocks. */
export const Callout = Node.create({
  name: "callout",
  group: "block",
  content: "block+",
  defining: true,

  addAttributes: () => ({
    icon: {
      default: DEFAULT_CALLOUT_ICON,
      parseHTML: (element: HTMLElement) => element.dataset.icon || DEFAULT_CALLOUT_ICON,
      renderHTML: ({ icon }) => ({ "data-icon": icon as string }),
    },
  }),
  parseHTML: () => [{ tag: "aside" }],
  renderHTML: ({ HTMLAttributes }) => ["aside", mergeAttributes(HTMLAttributes), 0],
  renderMarkdown: (node, helpers) =>
    `${String(node.attrs?.icon)} ${helpers.renderChildren(node.content ?? [], "\n\n")}`
      .split("\n")
      .map((line) => `> ${line}`.trimEnd())
      .join("\n"),

  addCommands() {
    return {
      setCallout:
        () =>
        ({ commands }) =>
          commands.wrapIn(this.name),
    };
  },
  addInputRules() {
    return [wrappingInputRule({ find: /^!!\s$/, type: this.type })];
  },
  addNodeView: () => ReactNodeViewRenderer(CalloutView),
});

const pageAttributes = () => ({
  id: {
    default: null,
    parseHTML: (element: HTMLElement) => element.dataset.page ?? null,
    renderHTML: ({ id }: Record<string, unknown>) => ({ "data-page": id as string }),
  },
});

const pageMarkdown = (node: { attrs?: Record<string, unknown> }) =>
  `[Page](${window.location.origin}${window.location.pathname.replace(/[^/]*$/, "")}${String(node.attrs?.id)})`;

/** A line that opens another page. It shows the title that the page has now. */
export const PageLink = Node.create({
  name: "pageLink",
  group: "block",
  atom: true,
  draggable: true,
  addAttributes: pageAttributes,
  parseHTML: () => [{ tag: "div[data-page]" }],
  renderHTML: ({ HTMLAttributes }) => ["div", HTMLAttributes],
  renderMarkdown: pageMarkdown,
  addNodeView: () => ReactNodeViewRenderer(PageLinkView),
});

/** A database inside the page. The database is a page of its own, below this one. */
export const DatabaseBlock = Node.create({
  name: "databaseView",
  group: "block",
  atom: true,
  draggable: true,
  addAttributes: () => ({
    id: {
      default: null,
      parseHTML: (element: HTMLElement) => element.dataset.database ?? null,
      renderHTML: ({ id }: Record<string, unknown>) => ({ "data-database": id as string }),
    },
  }),
  parseHTML: () => [{ tag: "div[data-database]" }],
  renderHTML: ({ HTMLAttributes }) => ["div", HTMLAttributes],
  renderMarkdown: (node) =>
    `[Database](${window.location.origin}${window.location.pathname.replace(/[^/]*$/, "")}${String(node.attrs?.id)})`,
  // Its filters, cells and menus get their own clicks and keys.
  addNodeView: () =>
    ReactNodeViewRenderer(DatabaseBlockView, {
      stopEvent: ({ event }) => !event.type.startsWith("drag"),
    }),
});

/** The same inside a sentence. */
export const PageMention = Node.create({
  name: "pageMention",
  group: "inline",
  inline: true,
  atom: true,
  selectable: false,
  addAttributes: pageAttributes,
  parseHTML: () => [{ tag: "span[data-page]" }],
  renderHTML: ({ HTMLAttributes }) => ["span", HTMLAttributes],
  renderMarkdown: pageMarkdown,
  addNodeView: () => ReactNodeViewRenderer(PageMentionView, { as: "span" }),
});

export const lowlight = createLowlight(common);

export const CodeBlock = CodeBlockLowlight.extend({
  addNodeView: () => ReactNodeViewRenderer(CodeBlockView),
}).configure({
  lowlight,
  defaultLanguage: "plaintext",
  enableTabIndentation: true,
  tabSize: 2,
});
