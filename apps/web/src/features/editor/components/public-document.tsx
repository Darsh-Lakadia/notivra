"use client";

import type { Extensions, JSONContent } from "@tiptap/core";
import {
  EditorContent,
  type NodeViewProps,
  NodeViewWrapper,
  ReactNodeViewRenderer,
  useEditor,
} from "@tiptap/react";
import { FileText, Table2 } from "lucide-react";
import type { Route } from "next";
import Link from "next/link";
import { createContext, useContext } from "react";

import { formatSize } from "@/features/files";
import { PageIcon, titleOf } from "@/features/pages";
import type { PageSummary } from "@/lib/api/generated/types.gen";
import { cn } from "@/lib/utils";

import "../editor.css";
import { schemaExtensions } from "../extensions";

interface Shared {
  token: string;
  /** The pages the link shows that this page links to. */
  linked: PageSummary[];
}

const SharedContext = createContext<Shared | null>(null);

function useShared(): Shared {
  const shared = useContext(SharedContext);
  if (!shared) throw new Error("Public views need a PublicDocument around them.");
  return shared;
}

export const sharedPageHref = (token: string, pageId?: string) =>
  `/share/${token}${pageId ? `/${pageId}` : ""}` as Route;
export const sharedFileUrl = (token: string, fileId: string) =>
  `/api/v1/share/${token}/files/${fileId}`;

/** The same content as in the app, read-only, with files and links through the share link. */
export function PublicDocument({ content, token, linked }: Shared & { content: JSONContent }) {
  const editor = useEditor({
    extensions: PUBLIC_EXTENSIONS,
    content,
    editable: false,
    immediatelyRender: false,
    editorProps: { attributes: { class: "document", "aria-label": "Page content" } },
  });

  return (
    <SharedContext value={{ token, linked }}>
      <EditorContent editor={editor} />
    </SharedContext>
  );
}

function PublicMedia({ node }: NodeViewProps) {
  const { token } = useShared();
  const attrs = node.attrs as {
    fileId: string | null;
    src: string | null;
    caption: string;
    width: number | null;
    align: string;
  };
  const source = attrs.fileId ? sharedFileUrl(token, attrs.fileId) : attrs.src;
  const isVideo = node.type.name === "video";

  return (
    <NodeViewWrapper
      className="media-block"
      data-align={attrs.align}
      style={attrs.width ? { width: `${attrs.width}%` } : undefined}
    >
      {source &&
        (isVideo ? (
          <video src={source} controls preload="metadata" className="w-full rounded-md" />
        ) : (
          // The address leads to the storage, which next/image cannot load.
          // eslint-disable-next-line @next/next/no-img-element
          <img src={source} alt={attrs.caption} loading="lazy" className="rounded-md" />
        ))}
      {attrs.caption && <p className="mt-1.5 text-sm text-muted-foreground">{attrs.caption}</p>}
    </NodeViewWrapper>
  );
}

function PublicFile({ node }: NodeViewProps) {
  const { token } = useShared();
  const { fileId, name, size } = node.attrs as {
    fileId: string | null;
    name: string;
    size: number;
  };

  return (
    <NodeViewWrapper className="file-block">
      <div className="flex items-center gap-2.5 rounded-md px-2 py-1.5 hover:bg-accent/60">
        <FileText aria-hidden className="size-5 shrink-0 text-muted-foreground" />
        <div className="min-w-0 flex-1">
          {fileId ? (
            <a
              href={sharedFileUrl(token, fileId)}
              target="_blank"
              rel="noopener"
              className="block truncate font-medium hover:underline"
            >
              {name || "Untitled file"}
            </a>
          ) : (
            <span className="block truncate font-medium">{name || "Untitled file"}</span>
          )}
          <span className="text-xs text-muted-foreground">{formatSize(size)}</span>
        </div>
      </div>
    </NodeViewWrapper>
  );
}

function SharedLink({ id, className }: { id: string; className: string }) {
  const { token, linked } = useShared();
  const page = linked.find((item) => item.id === id);
  if (!page) {
    return (
      <span className={cn(className, "text-muted-foreground")}>
        <PageIcon icon={null} className="text-[1.1em]" />A page that is not shared
      </span>
    );
  }
  return (
    <Link
      href={sharedPageHref(token, id)}
      className={cn(
        "rounded-md outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring",
        className,
      )}
    >
      <PageIcon icon={page.icon} fileId={null} kind={page.kind} className="text-[1.1em]" />
      <span className="truncate font-medium underline decoration-foreground/20 underline-offset-4">
        {titleOf(page)}
      </span>
    </Link>
  );
}

function PublicPageLink({ node }: NodeViewProps) {
  return (
    <NodeViewWrapper className="page-link">
      <SharedLink
        id={node.attrs.id as string}
        className="-mx-1.5 flex items-center gap-2 px-1.5 py-1"
      />
    </NodeViewWrapper>
  );
}

function PublicPageMention({ node }: NodeViewProps) {
  return (
    <NodeViewWrapper as="span">
      <SharedLink
        id={node.attrs.id as string}
        className="inline-flex items-baseline gap-1 px-0.5"
      />
    </NodeViewWrapper>
  );
}

function PublicDatabase() {
  return (
    <NodeViewWrapper>
      <div className="flex items-center gap-2 rounded-md border px-3 py-2.5 text-sm text-muted-foreground">
        <Table2 aria-hidden className="size-4" />A database. Its rows can be seen in the app, by the
        people it is shared with.
      </div>
    </NodeViewWrapper>
  );
}

const VIEWS: Record<string, Parameters<typeof ReactNodeViewRenderer>[0]> = {
  image: PublicMedia,
  video: PublicMedia,
  file: PublicFile,
  pageLink: PublicPageLink,
  databaseView: PublicDatabase,
};

const PUBLIC_EXTENSIONS: Extensions = schemaExtensions.map((extension) => {
  if (extension.name === "pageMention") {
    return extension.extend({
      addNodeView: () => ReactNodeViewRenderer(PublicPageMention, { as: "span" }),
    });
  }
  const view = VIEWS[extension.name];
  return view ? extension.extend({ addNodeView: () => ReactNodeViewRenderer(view) }) : extension;
});
