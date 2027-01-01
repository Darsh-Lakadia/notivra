import type { JSONContent } from "@tiptap/core";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

import { LinkedPage } from "./page-link-view";

const SAFE_LINK = /^(https?:|mailto:)/i;

/** A saved comment. The API keeps only paragraphs, text, marks, breaks and mentions. */
export function CommentText({ body, className }: { body: JSONContent; className?: string }) {
  return (
    <div className={cn("comment-text text-sm", className)}>
      {(body.content ?? []).map((paragraph, index) => (
        <p key={index}>{(paragraph.content ?? []).map(renderInline)}</p>
      ))}
    </div>
  );
}

function renderInline(node: JSONContent, index: number): ReactNode {
  switch (node.type ?? "") {
    case "hardBreak":
      return <br key={index} />;
    case "mention":
      return (
        <span key={index} data-type="mention">
          @{String(node.attrs?.label ?? "")}
        </span>
      );
    case "pageMention":
      return (
        <LinkedPage
          key={index}
          id={String(node.attrs?.id)}
          className="inline-flex max-w-full items-center gap-0.5 px-0.5 align-bottom"
        />
      );
    case "text":
      return <span key={index}>{withMarks(node.text ?? "", node.marks ?? [])}</span>;
    default:
      return null;
  }
}

function withMarks(text: string, marks: NonNullable<JSONContent["marks"]>): ReactNode {
  return marks.reduce<ReactNode>((inner, mark) => {
    switch (mark.type) {
      case "bold":
        return <strong>{inner}</strong>;
      case "italic":
        return <em>{inner}</em>;
      case "strike":
        return <s>{inner}</s>;
      case "code":
        return <code>{inner}</code>;
      case "link": {
        const href = String(mark.attrs?.href ?? "");
        return SAFE_LINK.test(href) ? (
          <a href={href} target="_blank" rel="noopener noreferrer nofollow">
            {inner}
          </a>
        ) : (
          inner
        );
      }
      default:
        return inner;
    }
  }, text);
}
