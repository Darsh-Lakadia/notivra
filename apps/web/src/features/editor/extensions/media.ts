import { mergeAttributes, Node } from "@tiptap/core";
import { ReactNodeViewRenderer } from "@tiptap/react";

import { fileUrl } from "@/features/files";

import { FileView } from "../components/file-view";
import { MediaView } from "../components/media-view";

export type MediaKind = "image" | "video" | "file";

const absolute = (fileId: string) => `${window.location.origin}${fileUrl(fileId)}`;

/** Only addresses that cannot run anything, from other websites. */
const safeSource = (value: string | null) => (value && /^https:\/\//i.test(value) ? value : null);

const fileAttributes = () => ({
  fileId: {
    default: null,
    parseHTML: (element: HTMLElement) => element.dataset.file ?? null,
    renderHTML: ({ fileId }: Record<string, unknown>) =>
      fileId ? { "data-file": fileId as string } : {},
  },
  caption: {
    default: "",
    parseHTML: (element: HTMLElement) =>
      element.getAttribute("alt") ?? element.getAttribute("title") ?? "",
    rendered: false,
  },
});

const visualAttributes = () => ({
  ...fileAttributes(),
  /** For pictures from other websites. */
  src: {
    default: null,
    parseHTML: (element: HTMLElement) =>
      element.dataset.file ? null : safeSource(element.getAttribute("src")),
    rendered: false,
  },
  /** In percent of the page's width. `null` is the size of the picture, up to all of it. */
  width: {
    default: null,
    parseHTML: (element: HTMLElement) => Number(element.dataset.width) || null,
    renderHTML: ({ width }: Record<string, unknown>) =>
      width ? { "data-width": String(width as number) } : {},
  },
  align: {
    default: "center",
    parseHTML: (element: HTMLElement) => element.dataset.align ?? "center",
    renderHTML: ({ align }: Record<string, unknown>) => ({ "data-align": align as string }),
  },
  /** Width divided by height, so the page does not jump while it loads. */
  ratio: {
    default: null,
    parseHTML: (element: HTMLElement) => Number(element.dataset.ratio) || null,
    renderHTML: ({ ratio }: Record<string, unknown>) =>
      ratio ? { "data-ratio": String(ratio as number) } : {},
  },
});

const sourceOf = (attrs: Record<string, unknown>) =>
  attrs.fileId ? absolute(attrs.fileId as string) : ((attrs.src as string | null) ?? "");

const markdownLink = (attrs: Record<string, unknown> | undefined, fallback: string) => {
  if (!attrs) return "";
  const source = sourceOf(attrs);
  return source ? `[${(attrs.caption as string) || fallback}](${source})` : "";
};

export const Image = Node.create({
  name: "image",
  group: "block",
  atom: true,
  draggable: true,
  addAttributes: visualAttributes,
  parseHTML: () => [{ tag: "img[src]" }],
  renderHTML: ({ node, HTMLAttributes }) => [
    "img",
    mergeAttributes(HTMLAttributes, { src: sourceOf(node.attrs), alt: node.attrs.caption }),
  ],
  markdownTokenName: "image",
  parseMarkdown: (token) => ({
    type: "image",
    attrs: { src: safeSource(token.href ?? null), caption: token.text ?? "" },
  }),
  renderMarkdown: (node) => `!${markdownLink(node.attrs, "Image")}`,
  addNodeView: () => ReactNodeViewRenderer(MediaView),
});

export const Video = Node.create({
  name: "video",
  group: "block",
  atom: true,
  draggable: true,
  addAttributes: visualAttributes,
  parseHTML: () => [{ tag: "video[data-file]" }, { tag: "video[src]" }],
  renderHTML: ({ node, HTMLAttributes }) => [
    "video",
    mergeAttributes(HTMLAttributes, { src: sourceOf(node.attrs), controls: "true" }),
  ],
  renderMarkdown: (node) => markdownLink(node.attrs, "Video"),
  addNodeView: () => ReactNodeViewRenderer(MediaView),
});

/** An attachment of any type. */
export const FileBlock = Node.create({
  name: "file",
  group: "block",
  atom: true,
  draggable: true,
  addAttributes: () => ({
    ...fileAttributes(),
    name: {
      default: "",
      parseHTML: (element: HTMLElement) => element.dataset.name ?? element.textContent ?? "",
      renderHTML: ({ name }: Record<string, unknown>) => ({ "data-name": name as string }),
    },
    size: {
      default: 0,
      parseHTML: (element: HTMLElement) => Number(element.dataset.size) || 0,
      renderHTML: ({ size }: Record<string, unknown>) => ({ "data-size": String(size as number) }),
    },
    type: {
      default: "",
      parseHTML: (element: HTMLElement) => element.dataset.type ?? "",
      renderHTML: ({ type }: Record<string, unknown>) => ({ "data-type-of-file": type as string }),
    },
  }),
  parseHTML: () => [{ tag: "a[data-file]" }],
  renderHTML: ({ node, HTMLAttributes }) => [
    "a",
    mergeAttributes(HTMLAttributes, { href: sourceOf(node.attrs) }),
    (node.attrs.name as string) || "File",
  ],
  renderMarkdown: (node) => markdownLink(node.attrs, (node.attrs?.name as string) || "File"),
  addNodeView: () => ReactNodeViewRenderer(FileView),
});

export const MEDIA_NODES = [Image, Video, FileBlock];
