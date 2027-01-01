"use client";

import { useCallback } from "react";
import { toast } from "sonner";

import { pickFiles, startUpload, uploadError } from "@/features/files";
import { getJob, importIntoPage } from "@/lib/api/generated/sdk.gen";
import type { JobResponse } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";

import { useCreatePage } from "./use-create-page";
import { isFinished } from "./use-job";

/** What the API reads. Keep in step with IMPORT_FORMATS in apps/api/app/modules/pages/transfer.py. */
export const IMPORT_ACCEPT = ".md,.markdown,.txt,.html,.htm,.docx,.pdf";
const POLL_EVERY = 1500;

/** Uploads the file to the page and starts the import. Returns the job's ID. */
export async function startImport(pageId: string, file: File): Promise<string> {
  const upload = startUpload(pageId, file);
  const uploaded = await upload.done;
  if (!uploaded) throw new Error(uploadError(upload.id) ?? "The upload failed.");
  const { data, error } = await importIntoPage({
    path: { page_id: pageId },
    body: { file_id: uploaded.id },
  });
  if (error) throw new Error(errorMessage(error));
  return data.id;
}

export async function waitForJob(jobId: string): Promise<JobResponse> {
  for (;;) {
    const { data, error } = await getJob({ path: { job_id: jobId } });
    if (error) throw new Error(errorMessage(error));
    if (isFinished(data)) return data;
    await new Promise((resolve) => setTimeout(resolve, POLL_EVERY));
  }
}

/** Asks for a file, and makes a new page of it at the top of the workspace. */
export function useImportPage() {
  const { createPage } = useCreatePage();

  return useCallback(async () => {
    const [file] = await pickFiles({ accept: IMPORT_ACCEPT });
    if (!file) return;
    createPage(null, (pageId) => {
      const work = startImport(pageId, file)
        .then(waitForJob)
        .then((job) => {
          if (job.status === "failed") throw new Error(job.error ?? "The import failed.");
          return job;
        });
      toast.promise(work, {
        loading: `Importing ${file.name}…`,
        success: (job) => ({
          message: "Imported",
          description: job.warnings.length > 0 ? job.warnings.join(" ") : undefined,
        }),
        error: (error: unknown) => (error instanceof Error ? error.message : "The import failed."),
      });
    });
  }, [createPage]);
}
