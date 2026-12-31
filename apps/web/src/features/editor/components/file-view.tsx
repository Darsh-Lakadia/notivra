"use client";

import { type NodeViewProps, NodeViewWrapper } from "@tiptap/react";
import { Download, FileText, Music } from "lucide-react";

import { Button } from "@/components/ui/button";
import { downloadUrl, fileUrl, formatSize, useFile, useUpload } from "@/features/files";
import { getProblem } from "@/lib/api/problem";
import { cn } from "@/lib/utils";

import { UploadStatus } from "./upload-status";

/** Types that a browser opens in a tab of its own. */
const OPENS_IN_TAB = ["application/pdf", "text/plain"];

export function FileView({ node, deleteNode }: NodeViewProps) {
  const { fileId, name, size, type } = node.attrs as {
    fileId: string | null;
    name: string;
    size: number;
    type: string;
  };
  const upload = useUpload(fileId);
  // Whether somebody else is still uploading it, or it is gone.
  const file = useFile(fileId, { enabled: !upload });
  const isGone = getProblem(file.error)?.status === 404 || !fileId;
  const isReady = upload ? upload.status === "done" : Boolean(file.data?.content_type);
  const isAudio = type.startsWith("audio/");
  const Icon = isAudio ? Music : FileText;
  const opensInTab = OPENS_IN_TAB.includes(type);

  return (
    <NodeViewWrapper className="file-block" data-drag-handle>
      <div
        className={cn(
          "group/file flex items-center gap-2.5 rounded-md px-2 py-1.5 hover:bg-accent/60",
          isGone && "opacity-60",
        )}
      >
        <Icon className="size-5 shrink-0 text-muted-foreground" />
        <div className="min-w-0 flex-1">
          {isReady && fileId ? (
            <a
              href={opensInTab ? fileUrl(fileId) : downloadUrl(fileId)}
              target={opensInTab ? "_blank" : undefined}
              rel="noopener"
              className="block truncate font-medium hover:underline"
              {...(!opensInTab && { download: name })}
            >
              {name || "Untitled file"}
            </a>
          ) : (
            <span className="block truncate font-medium">{name || "Untitled file"}</span>
          )}
          <span className="text-xs text-muted-foreground">
            {isGone
              ? "This file was deleted, or you have no access to it."
              : !isReady && !upload
                ? "Somebody is still uploading this file…"
                : formatSize(size)}
          </span>
        </div>
        {isReady && fileId && (
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={`Download ${name}`}
            className="opacity-0 group-hover/file:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-100"
            asChild
          >
            <a href={downloadUrl(fileId)} download={name}>
              <Download />
            </a>
          </Button>
        )}
      </div>
      {upload && <UploadStatus upload={upload} onRemove={deleteNode} className="mt-1 w-fit" />}
      {isAudio && isReady && fileId && (
        <audio controls preload="metadata" src={fileUrl(fileId)} className="mt-1 w-full" />
      )}
    </NodeViewWrapper>
  );
}
