"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import * as Y from "yjs";

import { useCurrentUser } from "@/features/auth";
import { pageHref, refreshPages, titleOf } from "@/features/pages";
import { canCreatePages, useWorkspace } from "@/features/workspaces";
import { createPage } from "@/lib/api/generated/sdk.gen";
import { toastError } from "@/lib/toast-error";

import { DocumentConnection } from "../connection";

/** Ways out when the server does not accept the changes that are on this device. */
export function useRescue(connection: DocumentConnection) {
  const user = useCurrentUser();
  const workspace = useWorkspace();
  const queryClient = useQueryClient();
  const router = useRouter();
  const [isCopying, setIsCopying] = useState(false);

  const copy = async () => {
    setIsCopying(true);
    try {
      const id = crypto.randomUUID();
      const { error } = await createPage({ body: { id, workspace_id: workspace.id } });
      if (error) return toastError(error);
      if (!(await fillPage(user.id, id, connection.doc))) {
        toast.error("The copy could not be made. Your changes are still on this device.");
        return;
      }
      await connection.discard();
      await refreshPages(queryClient, workspace.id);
      router.push(pageHref(workspace.id, id));
    } finally {
      setIsCopying(false);
    }
  };

  const download = async () => {
    const { toMarkdown } = await import("../utils/to-markdown");
    const title = titleOf({ title: connection.title.toJSON() });
    const file = new Blob([toMarkdown(title, connection.content)], { type: "text/markdown" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(file);
    link.download = `${title.replace(/[\\/:*?"<>|]/g, " ").slice(0, 100)}.md`;
    link.click();
    URL.revokeObjectURL(link.href);
  };

  return { canCopy: canCreatePages(workspace.role), copy, isCopying, download };
}

/** Whether the new page has everything, confirmed by the server. */
function fillPage(userId: string, pageId: string, source: Y.Doc): Promise<boolean> {
  return new Promise((resolve) => {
    let filled = false;
    const finish = (success: boolean) => {
      window.clearTimeout(timer);
      target.destroy();
      resolve(success);
    };
    const timer = window.setTimeout(() => finish(false), 30_000);
    const target = new DocumentConnection(userId, pageId, ({ ready, unsaved, problem }) => {
      if (problem) finish(false);
      else if (ready && !filled) {
        filled = true;
        Y.applyUpdate(target.doc, Y.encodeStateAsUpdate(source));
      } else if (filled && !unsaved) finish(true);
    });
  });
}
