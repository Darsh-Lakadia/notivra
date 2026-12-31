"use client";

import {
  type QueryClient,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  countUnreadNotificationsOptions,
  listNotificationsInfiniteOptions,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { markAllNotificationsRead, markNotificationRead } from "@/lib/api/generated/sdk.gen";
import { toastError } from "@/lib/toast-error";

const KEYS = [[{ _id: "listNotifications" }], [{ _id: "countUnreadNotifications" }]];

/** Load the inbox again, after something happened. */
export async function refreshInbox(client: QueryClient): Promise<void> {
  await Promise.all(KEYS.map((queryKey) => client.invalidateQueries({ queryKey })));
}

export function useUnreadCount(workspaceId: string): number {
  const { data } = useQuery(
    countUnreadNotificationsOptions({ path: { workspace_id: workspaceId } }),
  );
  return data?.count ?? 0;
}

export function useNotifications(workspaceId: string, unreadOnly: boolean, enabled: boolean) {
  const options = { path: { workspace_id: workspaceId }, query: { unread: unreadOnly } };
  return useInfiniteQuery({
    ...listNotificationsInfiniteOptions(options),
    initialPageParam: options,
    getNextPageParam: (part: { next_cursor?: string | null }) => part.next_cursor,
    staleTime: 0,
    enabled,
  });
}

export function useMarkRead(workspaceId: string) {
  const client = useQueryClient();
  const { mutate } = useMutation({
    mutationFn: async (notificationId: string | null) => {
      const path = { workspace_id: workspaceId };
      await (notificationId
        ? markNotificationRead({
            path: { ...path, notification_id: notificationId },
            throwOnError: true,
          })
        : markAllNotificationsRead({ path, throwOnError: true }));
    },
    onSuccess: () => refreshInbox(client),
    onError: toastError,
  });
  return mutate;
}
