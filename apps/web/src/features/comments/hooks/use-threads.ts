"use client";

import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { JSONContent } from "@tiptap/core";

import {
  listThreadsOptions,
  listThreadsQueryKey,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import {
  deleteComment,
  deleteThread,
  editComment,
  reopenThread,
  replyToThread,
  resolveThread,
  startThread,
} from "@/lib/api/generated/sdk.gen";
import type { ThreadResponse } from "@/lib/api/generated/types.gen";
import { toastError } from "@/lib/toast-error";

const threadsKey = (pageId: string) => listThreadsQueryKey({ path: { page_id: pageId } });

/** Every thread of the page, open and resolved, in the order they were started. */
export function useThreads(pageId: string) {
  return useQuery(listThreadsOptions({ path: { page_id: pageId } }));
}

/** Load the threads of a page again, after someone else changed them. */
export async function refreshThreads(client: QueryClient, pageId: string): Promise<void> {
  await client.invalidateQueries({ queryKey: threadsKey(pageId) });
}

interface Start {
  id: string;
  body: JSONContent;
  /** The text it is about, for a thread on a part of the page. */
  quote?: string;
}

/** What can be done with the comments of a page. Each change puts the thread in the cache. */
export function useThreadActions(pageId: string) {
  const client = useQueryClient();
  const key = threadsKey(pageId);
  const put = (thread: ThreadResponse) =>
    client.setQueryData<ThreadResponse[]>(key, (threads = []) =>
      threads.some(({ id }) => id === thread.id)
        ? threads.map((item) => (item.id === thread.id ? thread : item))
        : [...threads, thread],
    );
  const drop = (threadId: string) =>
    client.setQueryData<ThreadResponse[]>(key, (threads) =>
      threads?.filter(({ id }) => id !== threadId),
    );

  const { mutateAsync, isPending } = useMutation({
    mutationFn: (change: () => Promise<ThreadResponse | null | undefined>) => change(),
    onError: toastError,
  });

  return {
    isPending,
    start: ({ id, body, quote }: Start) =>
      mutateAsync(async () => {
        const { data } = await startThread({
          path: { page_id: pageId },
          body: { id, body, is_inline: quote !== undefined, quote: quote ?? null },
          throwOnError: true,
        });
        put(data);
        return data;
      }),
    reply: (threadId: string, body: JSONContent) =>
      mutateAsync(async () => {
        const { data } = await replyToThread({
          path: { thread_id: threadId },
          body: { body },
          throwOnError: true,
        });
        put(data);
        return data;
      }),
    edit: (commentId: string, body: JSONContent) =>
      mutateAsync(async () => {
        const { data } = await editComment({
          path: { comment_id: commentId },
          body: { body },
          throwOnError: true,
        });
        put(data);
        return data;
      }),
    /** Resolves to null when it was the last comment, which deletes the thread. */
    deleteComment: (threadId: string, commentId: string) =>
      mutateAsync(async () => {
        const { data } = await deleteComment({
          path: { comment_id: commentId },
          throwOnError: true,
        });
        if (data) put(data);
        else drop(threadId);
        return data;
      }),
    setResolved: (threadId: string, resolved: boolean) =>
      mutateAsync(async () => {
        const change = resolved ? resolveThread : reopenThread;
        const { data } = await change({ path: { thread_id: threadId }, throwOnError: true });
        put(data);
        return data;
      }),
    deleteThread: (threadId: string) =>
      mutateAsync(async () => {
        await deleteThread({ path: { thread_id: threadId }, throwOnError: true });
        drop(threadId);
        return null;
      }),
  };
}
