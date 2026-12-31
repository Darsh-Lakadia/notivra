"use client";

import { RotateCw, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { formatSize, type Upload } from "@/features/files";
import { cn } from "@/lib/utils";

interface UploadStatusProps {
  upload: Upload;
  /** Takes the block away. */
  onRemove: () => void;
  className?: string;
}

/** Progress while a file is being sent from this tab, and what went wrong. */
export function UploadStatus({ upload, onRemove, className }: UploadStatusProps) {
  if (upload.status === "failed") {
    return (
      <div
        role="alert"
        className={cn(
          "flex flex-wrap items-center gap-2 rounded-md bg-destructive/10 px-3 py-2 text-sm",
          className,
        )}
      >
        <span className="min-w-0 flex-1 text-destructive">{upload.error}</span>
        {upload.canRetry && (
          <Button variant="outline" size="sm" onClick={upload.retry}>
            <RotateCw />
            Try again
          </Button>
        )}
        <Button variant="ghost" size="sm" onClick={onRemove}>
          Remove
        </Button>
      </div>
    );
  }
  if (upload.status !== "uploading") return null;
  const percent = upload.size ? Math.round((upload.sent / upload.size) * 100) : 0;
  return (
    <div
      className={cn(
        "flex items-center gap-2 rounded-md bg-background/90 px-2.5 py-1.5 text-xs shadow-sm ring-1 ring-foreground/10 backdrop-blur",
        className,
      )}
    >
      <div
        role="progressbar"
        aria-label={`Uploading ${upload.name}`}
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-1.5 w-24 overflow-hidden rounded-full bg-muted"
      >
        <div className="h-full bg-primary transition-[width]" style={{ width: `${percent}%` }} />
      </div>
      <span className="text-muted-foreground tabular-nums">
        {formatSize(upload.sent)} of {formatSize(upload.size)}
      </span>
      <Button
        variant="ghost"
        size="icon-xs"
        aria-label="Cancel upload"
        onClick={() => {
          upload.cancel();
          onRemove();
        }}
      >
        <X />
      </Button>
    </div>
  );
}
