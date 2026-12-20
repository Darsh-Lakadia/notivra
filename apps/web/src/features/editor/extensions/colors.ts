import { Mark, mergeAttributes } from "@tiptap/core";

/** Stored by name, so that each theme can show a shade that is easy to read. */
export const COLORS = [
  "gray",
  "brown",
  "orange",
  "yellow",
  "green",
  "blue",
  "purple",
  "pink",
  "red",
] as const;

export type Color = (typeof COLORS)[number];

const colorAttribute = (attribute: string) => ({
  color: {
    default: null,
    parseHTML: (element: HTMLElement) => element.getAttribute(attribute),
    renderHTML: ({ color }: Record<string, unknown>) => ({ [attribute]: color as string }),
  },
});

/** Unknown colors, for example from a pasted page, are left out. */
const ifKnown = (attribute: string) => (element: HTMLElement) =>
  COLORS.includes(element.getAttribute(attribute) as Color) ? null : false;

export const TextColor = Mark.create({
  name: "textColor",
  addAttributes: () => colorAttribute("data-color"),
  parseHTML: () => [{ tag: "span[data-color]", getAttrs: ifKnown("data-color") }],
  renderHTML: ({ HTMLAttributes }) => ["span", mergeAttributes(HTMLAttributes), 0],
});

export const Highlight = Mark.create({
  name: "highlight",
  addAttributes: () => colorAttribute("data-highlight"),
  parseHTML: () => [{ tag: "mark[data-highlight]", getAttrs: ifKnown("data-highlight") }],
  renderHTML: ({ HTMLAttributes }) => ["mark", mergeAttributes(HTMLAttributes), 0],
});
