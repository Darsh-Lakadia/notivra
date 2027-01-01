"use client";

import { CircleAlert, Download, LoaderCircle } from "lucide-react";
import { type FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { formatSize } from "@/features/files";
import { exportPage } from "@/lib/api/generated/sdk.gen";
import type { ExportRequest, JobResponse } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";

import { downloadJobUrl, useJob } from "../hooks/use-job";
import { titleOf } from "../utils/page";

type ExportFormat = ExportRequest["format"];

const FORMATS: { value: ExportFormat; label: string; hint: string }[] = [
  { value: "pdf", label: "PDF", hint: "For reading and printing. Pages inside follow each other." },
  { value: "docx", label: "Word", hint: "For editing in Word, Pages or Google Docs." },
  {
    value: "markdown",
    label: "Markdown",
    hint: "Plain text files. With files or pages inside, a ZIP file.",
  },
  {
    value: "html",
    label: "HTML",
    hint: "Web pages that open in any browser. With files or pages inside, a ZIP file.",
  },
  { value: "json", label: "JSON", hint: "The content as data, for other programs." },
];

interface ExportDialogProps {
  page: { id: string; title: string };
  onClose: () => void;
}

export function ExportDialog({ page, onClose }: ExportDialogProps) {
  const [format, setFormat] = useState<ExportFormat>("pdf");
  const [includeSubpages, setIncludeSubpages] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const job = useJob(jobId).data;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSending(true);
    setError(null);
    const { data, error } = await exportPage({
      path: { page_id: page.id },
      body: { format, include_subpages: includeSubpages },
    });
    setSending(false);
    if (error) return setError(errorMessage(error));
    setJobId(data.id);
  };

  const hint = FORMATS.find((item) => item.value === format)?.hint;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Export {titleOf(page)}</DialogTitle>
          <DialogDescription>
            The file is made in the background. You can close this and find it in your inbox.
          </DialogDescription>
        </DialogHeader>
        {jobId ? (
          <ExportProgress job={job} onClose={onClose} />
        ) : (
          <form onSubmit={submit} className="flex flex-col gap-5">
            <div className="flex flex-col gap-2">
              <Label>Format</Label>
              <Select value={format} onValueChange={(value) => setFormat(value as ExportFormat)}>
                <SelectTrigger aria-label="Format" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {FORMATS.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <p className="text-xs text-muted-foreground">{hint}</p>
            </div>
            <div className="flex items-center justify-between gap-4">
              <Label htmlFor="include-subpages" className="flex flex-col items-start gap-1">
                Include pages inside
                <span className="text-xs font-normal text-muted-foreground">
                  And the pages inside those. Pages you cannot open are left out.
                </span>
              </Label>
              <Switch
                id="include-subpages"
                checked={includeSubpages}
                onCheckedChange={setIncludeSubpages}
              />
            </div>
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <DialogFooter>
              <Button type="button" variant="ghost" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" disabled={sending}>
                Export
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

function ExportProgress({ job, onClose }: { job: JobResponse | undefined; onClose: () => void }) {
  if (job?.status === "failed") {
    return (
      <>
        <p role="alert" className="flex items-start gap-2 text-sm text-destructive">
          <CircleAlert className="mt-0.5 size-4 shrink-0" />
          {job.error ?? "The export failed."}
        </p>
        <DialogFooter>
          <Button onClick={onClose}>Close</Button>
        </DialogFooter>
      </>
    );
  }
  if (job?.status === "done") {
    return (
      <>
        <p className="text-sm">
          <span className="font-medium">{job.result_name}</span>
          {job.result_size !== null && (
            <span className="text-muted-foreground"> · {formatSize(job.result_size)}</span>
          )}
        </p>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Close
          </Button>
          <Button asChild>
            <a href={downloadJobUrl(job.id)} download>
              <Download />
              Download
            </a>
          </Button>
        </DialogFooter>
      </>
    );
  }
  return (
    <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
      <LoaderCircle className="size-4 animate-spin" />
      {job?.status === "running" ? "Exporting…" : "Waiting for its turn…"}
    </p>
  );
}
