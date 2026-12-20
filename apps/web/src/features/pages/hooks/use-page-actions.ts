"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { useWorkspace } from "@/features/workspaces";
import {
  addFavoriteMutation,
  archivePageMutation,
  deletePageMutation,
  duplicatePageMutation,
  removeFavoriteMutation,
  restorePageMutation,
  trashPageMutation,
  unarchivePageMutation,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { toastError } from "@/lib/toast-error";

import { refreshPages } from "../cache";
import { favoritesOptions } from "../queries";
import { pageHref } from "../utils/page";

/** What the page menu and the trash can do with a page. */
export function usePageActions(pageId: string) {
  const { id: workspaceId } = useWorkspace();
  const queryClient = useQueryClient();
  const router = useRouter();
  const favorites = useQuery(favoritesOptions(workspaceId));
  const variables = { path: { page_id: pageId } };
  const refresh = () => refreshPages(queryClient, workspaceId);
  const callbacks = { onSuccess: refresh, onError: toastError };

  const addFavorite = useMutation({ ...addFavoriteMutation(), ...callbacks });
  const removeFavorite = useMutation({ ...removeFavoriteMutation(), ...callbacks });
  const unarchive = useMutation({ ...unarchivePageMutation(), ...callbacks });
  const restore = useMutation({ ...restorePageMutation(), ...callbacks });
  const archive = useMutation({
    ...archivePageMutation(),
    onSuccess: () => {
      const undo = { label: "Undo", onClick: () => unarchive.mutate(variables) };
      toast("Page archived", { action: undo });
      return refresh();
    },
    onError: toastError,
  });
  const trash = useMutation({
    ...trashPageMutation(),
    onSuccess: () => {
      const undo = { label: "Undo", onClick: () => restore.mutate(variables) };
      toast("Page moved to the trash", { action: undo });
      return refresh();
    },
    onError: toastError,
  });
  const deleteForever = useMutation({
    ...deletePageMutation(),
    onSuccess: async () => {
      if (window.location.pathname === pageHref(workspaceId, pageId)) {
        router.replace(`/w/${workspaceId}`);
      }
      await refresh();
    },
    onError: toastError,
  });
  const duplicate = useMutation({
    ...duplicatePageMutation(),
    onSuccess: async (copy) => {
      await refresh();
      router.push(pageHref(workspaceId, copy.id));
    },
    onError: toastError,
  });

  const isFavorite = favorites.data?.some(({ id }) => id === pageId) ?? false;
  return {
    isFavorite,
    toggleFavorite: () => (isFavorite ? removeFavorite : addFavorite).mutate(variables),
    duplicate: () => duplicate.mutate({ ...variables, body: {} }),
    archive: () => archive.mutate(variables),
    unarchive: () => unarchive.mutate(variables),
    trash: () => trash.mutate(variables),
    restore: () => restore.mutate(variables),
    deleteForever: () => deleteForever.mutate(variables),
    copyLink: async () => {
      await navigator.clipboard.writeText(window.location.origin + pageHref(workspaceId, pageId));
      toast("Link copied");
    },
  };
}
