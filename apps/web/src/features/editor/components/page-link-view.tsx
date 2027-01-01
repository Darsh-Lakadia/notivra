"use client";

import { useQuery } from "@tanstack/react-query";
import { type NodeViewProps, NodeViewWrapper } from "@tiptap/react";
import Link from "next/link";

import { PageIcon, pageHref, titleOf } from "@/features/pages";
import { getPageOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import { getProblem } from "@/lib/api/problem";
import { cn } from "@/lib/utils";

const linkStyle =
  "rounded-md outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring";
const titleStyle = "font-medium underline decoration-foreground/20 underline-offset-4";

/** The page as it is called now, which may differ from when the link was made. */
export function LinkedPage({ id, className }: { id: string; className: string }) {
  const page = useQuery(getPageOptions({ path: { page_id: id } }));

  if (page.data) {
    return (
      <Link
        href={pageHref(page.data.workspace_id, id)}
        draggable={false}
        className={cn(linkStyle, className, page.data.deleted_at && "opacity-60")}
      >
        <PageIcon
          icon={page.data.icon}
          fileId={page.data.icon_file_id}
          kind={page.data.kind}
          className="text-[1.1em]"
        />
        <span className={cn(titleStyle, "truncate")}>{titleOf(page.data)}</span>
        {page.data.deleted_at && <span className="text-sm">(in the trash)</span>}
      </Link>
    );
  }
  const isGone = getProblem(page.error)?.status === 404;
  return (
    <span className={cn(className, "text-muted-foreground")}>
      <PageIcon icon={null} className="text-[1.1em]" />
      {page.isPending ? "Loading…" : isGone ? "No access to this page" : "Page could not be loaded"}
    </span>
  );
}

export function PageLinkView({ node }: NodeViewProps) {
  return (
    <NodeViewWrapper className="page-link">
      <LinkedPage
        id={node.attrs.id as string}
        className="-mx-1.5 flex items-center gap-2 px-1.5 py-1"
      />
    </NodeViewWrapper>
  );
}

export function PageMentionView({ node }: NodeViewProps) {
  return (
    <NodeViewWrapper as="span">
      <LinkedPage
        id={node.attrs.id as string}
        className="inline-flex max-w-full items-center gap-0.5 px-0.5 align-bottom"
      />
    </NodeViewWrapper>
  );
}
