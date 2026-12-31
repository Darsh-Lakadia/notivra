"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import {
  getCurrentUserQueryKey,
  removeAvatarMutation,
  setAvatarMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { toastError } from "@/lib/toast-error";

const SIZE = 256;

/** The middle square of the image, small enough to upload in one request. */
export async function toAvatar(file: File): Promise<Blob> {
  const bitmap = await createImageBitmap(file);
  const side = Math.min(bitmap.width, bitmap.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIZE;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("This browser cannot draw images.");
  context.drawImage(
    bitmap,
    (bitmap.width - side) / 2,
    (bitmap.height - side) / 2,
    side,
    side,
    0,
    0,
    SIZE,
    SIZE,
  );
  bitmap.close();
  return new Promise((resolve, reject) =>
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("The image could not be read."))),
      "image/jpeg",
      0.88,
    ),
  );
}

export function useAvatar() {
  const queryClient = useQueryClient();
  const callbacks = {
    onSuccess: (user: Parameters<typeof queryClient.setQueryData>[1]) =>
      queryClient.setQueryData(getCurrentUserQueryKey(), user),
    onError: toastError,
  };
  const set = useMutation({ ...setAvatarMutation(), ...callbacks });
  const remove = useMutation({ ...removeAvatarMutation(), ...callbacks });
  return {
    upload: async (file: File) => {
      try {
        set.mutate({ body: await toAvatar(file) });
      } catch {
        toastError(new Error("This image could not be read. Try a JPEG or PNG file."));
      }
    },
    remove: () => remove.mutate({}),
    isPending: set.isPending || remove.isPending,
  };
}
