"use client";

import { useState } from "react";
import { toast } from "sonner";

import { IMAGE_TYPES, pickFiles, startUpload, uploadError } from "@/features/files";

/** Lets the user choose an image for a page, and uploads it. */
export function useUploadImage(pageId: string) {
  const [preview, setPreview] = useState<string | null>(null);

  const upload = async (): Promise<string | null> => {
    const [file] = await pickFiles({ accept: IMAGE_TYPES.join(",") });
    if (!file) return null;
    const { id, done } = startUpload(pageId, file);
    setPreview(URL.createObjectURL(file));
    const uploaded = await done;
    setPreview(null);
    if (!uploaded) toast.error(uploadError(id) ?? "The image could not be uploaded.");
    return uploaded?.id ?? null;
  };

  /** Shows the image while it is on its way. */
  return { upload, preview };
}
