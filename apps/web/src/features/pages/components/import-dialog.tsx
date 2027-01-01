"use client";

import { CircleAlert, FileUp, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { pickFiles } from "@/features/files";

import { IMPORT_ACCEPT, startImport } from "../hooks/use-import-page";
import { isFinished, useJob } from "../hooks/use-job";
import { titleOf } from "../utils/page";

interface ImportDialogProps {
  page: { id: string; title: string };
  onClose: () => void;
}

export function ImportDialog({ page, onClose }: ImportDialogProps) {
  const [uploading, setUploading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const job = useJob(jobId).data;
  const done = job?.status === "done" ? job : null;

  useEffect(() => {
    if (!done) return;
    toast.success("Imported", {
      description: done.warnings.length > 0 ? done.warnings.join(" ") : undefined,
    });
    onClose();
  }, [done, onClose]);

  const choose = async () => {
    const [file] = await pickFiles({ accept: IMPORT_ACCEPT });
    if (!file) return;
    setError(null);
    setJobId(null);
    setUploading(file.name);
    try {
      setJobId(await startImport(page.id, file));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The import failed.");
    } finally {
      setUploading(null);
    }
  };

  const importing = jobId !== null && !(job && isFinished(job));
  const busy = uploading !== null || importing;
  const shownError = job?.status === "failed" ? (job.error ?? "The import failed.") : error;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Import into {titleOf(page)}</DialogTitle>
          <DialogDescription>
            Markdown, HTML, Word or PDF. The file replaces what the page says now. The current
            content stays in the page history.
          </DialogDescription>
        </DialogHeader>
        {busy ? (
          <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
            <LoaderCircle className="size-4 animate-spin" />
            {uploading !== null ? `Uploading ${uploading}…` : "Importing…"}
          </p>
        ) : (
          shownError && (
            <p role="alert" className="flex items-start gap-2 text-sm text-destructive">
              <CircleAlert className="mt-0.5 size-4 shrink-0" />
              {shownError}
            </p>
          )
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            {busy ? "Close" : "Cancel"}
          </Button>
          <Button onClick={choose} disabled={busy}>
            <FileUp />
            Choose a file
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
