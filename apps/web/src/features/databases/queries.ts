"use client";

import {
  keepPreviousData,
  type QueryClient,
  type InfiniteData,
  useInfiniteQuery,
  useQuery,
} from "@tanstack/react-query";

import {
  getDatabaseOptions,
  getDatabaseQueryKey,
  getRowQueryKey,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { groupDatabase, queryDatabase } from "@/lib/api/generated/sdk.gen";
import type {
  CursorPageRowResponse,
  GroupsRequest,
  QueryRequest,
  RowResponse,
} from "@/lib/api/generated/types.gen";

export const databaseKey = (databaseId: string) =>
  getDatabaseQueryKey({ path: { database_id: databaseId } });

export const rowsKey = (databaseId: string, request?: QueryRequest) =>
  request ? ["databaseRows", databaseId, request] : ["databaseRows", databaseId];

const groupsKey = (databaseId: string, request?: GroupsRequest) =>
  request ? ["databaseGroups", databaseId, request] : ["databaseGroups", databaseId];

export function useDatabase(databaseId: string) {
  return useQuery(getDatabaseOptions({ path: { database_id: databaseId } }));
}

/** Rows in parts, filtered and sorted by the server. */
export function useRows(databaseId: string, request: QueryRequest, enabled = true) {
  const query = useInfiniteQuery({
    queryKey: rowsKey(databaseId, request),
    queryFn: async ({ pageParam, signal }) => {
      const { data } = await queryDatabase({
        path: { database_id: databaseId },
        body: { ...request, cursor: pageParam },
        signal,
        throwOnError: true,
      });
      return data;
    },
    initialPageParam: null as string | null,
    getNextPageParam: (part) => part.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
    enabled,
  });
  const rows = query.data?.pages.flatMap((part) => part.data) ?? [];
  return { ...query, rows };
}

export function useGroups(databaseId: string, request: GroupsRequest | null) {
  return useQuery({
    queryKey: groupsKey(databaseId, request ?? undefined),
    queryFn: async ({ signal }) => {
      const { data } = await groupDatabase({
        path: { database_id: databaseId },
        body: request!,
        signal,
        throwOnError: true,
      });
      return data.data;
    },
    enabled: request !== null,
    placeholderData: keepPreviousData,
  });
}

/** After a change that can move rows between filters, groups or sort positions. */
export async function refreshRows(client: QueryClient, databaseId: string) {
  await Promise.all([
    client.invalidateQueries({ queryKey: rowsKey(databaseId) }),
    client.invalidateQueries({ queryKey: groupsKey(databaseId) }),
  ]);
}

export async function refreshDatabase(client: QueryClient, databaseId: string) {
  await Promise.all([
    client.invalidateQueries({ queryKey: databaseKey(databaseId) }),
    refreshRows(client, databaseId),
  ]);
}

/** Puts a changed row everywhere it is shown, without waiting for the lists to load again. */
export function placeRow(client: QueryClient, row: RowResponse) {
  client.setQueriesData<InfiniteData<CursorPageRowResponse>>(
    { queryKey: rowsKey(row.database_id) },
    (data) =>
      data && {
        ...data,
        pages: data.pages.map((part) => ({
          ...part,
          data: part.data.map((item) => (item.id === row.id ? row : item)),
        })),
      },
  );
  client.setQueryData(getRowQueryKey({ path: { row_id: row.id } }), row);
}
