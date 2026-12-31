"use client";

import { create } from "zustand";

import { deleteFile } from "@/lib/api/generated/sdk.gen";
import type { FileResponse } from "@/lib/api/generated/types.gen";
import { errorMessage, getProblem } from "@/lib/api/problem";

import { uploadFile } from "./upload";

export interface Upload {
  name: string;
  size: number;
  sent: number;
  /** Shows the file before it is uploaded. Only in this tab. */
  preview: string;
  status: "uploading" | "failed" | "done";
  error: string | null;
  /** Whether another attempt could work. */
  canRetry: boolean;
  retry: () => void;
  cancel: () => void;
}

interface UploadsState {
  uploads: Partial<Record<string, Upload>>;
  set: (id: string, upload: Partial<Upload>) => void;
}

const useUploads = create<UploadsState>()((set) => ({
  uploads: {},
  set: (id, upload) =>
    set(({ uploads }) => ({
      uploads: { ...uploads, [id]: { ...uploads[id], ...upload } as Upload },
    })),
}));

/** Why an upload from this tab failed. */
export const uploadError = (fileId: string) => useUploads.getState().uploads[fileId]?.error ?? null;

/** The upload of a file from this tab. Others have to ask the API about it. */
export const useUpload = (fileId: string | null) =>
  useUploads(({ uploads }) => (fileId ? uploads[fileId] : undefined));

/** Starts right away, and goes on when the user looks at other pages. */
export function startUpload(
  pageId: string,
  file: File,
): { id: string; done: Promise<FileResponse | null> } {
  const id = crypto.randomUUID();
  const { set } = useUploads.getState();
  let controller = new AbortController();

  async function run(): Promise<FileResponse | null> {
    controller = new AbortController();
    const { signal } = controller;
    // Leaving the page would stop the upload.
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    set(id, { status: "uploading", error: null });
    window.addEventListener("beforeunload", warn);
    try {
      const uploaded = await uploadFile({
        id,
        pageId,
        file,
        signal,
        onProgress: (sent) => set(id, { sent }),
      });
      set(id, { status: "done" });
      return uploaded;
    } catch (error) {
      const status = getProblem(error)?.status ?? 500;
      set(id, {
        status: "failed",
        error: signal.aborted ? "The upload was cancelled." : errorMessage(error),
        canRetry: !signal.aborted && status >= 500,
      });
      return null;
    } finally {
      window.removeEventListener("beforeunload", warn);
    }
  }

  set(id, {
    name: file.name,
    size: file.size,
    sent: 0,
    preview: URL.createObjectURL(file),
    canRetry: false,
    retry: () => void run(),
    cancel: () => {
      controller.abort();
      // Unfinished uploads are also deleted after some days, so a failure here is harmless.
      void deleteFile({ path: { file_id: id } });
    },
  });
  return { id, done: run() };
}
