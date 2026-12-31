"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { getRowQueryKey } from "@/lib/api/generated/@tanstack/react-query.gen";
import {
  createProperty,
  createRow,
  createView,
  deleteProperty,
  deleteView,
  getRow,
  setValue,
  updateProperty,
  updateView,
} from "@/lib/api/generated/sdk.gen";
import type {
  CreatePropertyRequest,
  CreateRowRequest,
  CreateViewRequest,
  DatabaseResponse,
  RowResponse,
  UpdatePropertyRequest,
  UpdateViewRequest,
  ViewResponse,
} from "@/lib/api/generated/types.gen";
import { getProblem } from "@/lib/api/problem";
import { toastError } from "@/lib/toast-error";

import { useValueConflict } from "../conflicts";
import { databaseKey, placeRow, refreshDatabase, refreshRows } from "../queries";

async function saveValue(row: RowResponse, propertyId: string, value: unknown) {
  const version = row.versions[propertyId];
  const { data } = await setValue({
    path: { row_id: row.id, property_id: propertyId },
    body: { value },
    headers: version === undefined ? {} : { "If-Match": version },
    throwOnError: true,
  });
  return data;
}

/** Properties and views. Every change loads the database again, as values may be converted. */
export function useSchemaActions(databaseId: string) {
  const client = useQueryClient();
  const refresh = () => refreshDatabase(client, databaseId);
  const path = { database_id: databaseId };

  const addProperty = useMutation({
    mutationFn: async (body: CreatePropertyRequest) =>
      (await createProperty({ path, body, throwOnError: true })).data,
    onSuccess: refresh,
    onError: toastError,
  });
  const changeProperty = useMutation({
    mutationFn: async ({ id, ...body }: UpdatePropertyRequest & { id: string }) =>
      (await updateProperty({ path: { property_id: id }, body, throwOnError: true })).data,
    onSuccess: refresh,
    onError: toastError,
  });
  const removeProperty = useMutation({
    mutationFn: (id: string) => deleteProperty({ path: { property_id: id }, throwOnError: true }),
    onSuccess: refresh,
    onError: toastError,
  });
  const addView = useMutation({
    mutationFn: async (body: CreateViewRequest) =>
      (await createView({ path, body, throwOnError: true })).data,
    onSuccess: refresh,
    onError: toastError,
  });
  const changeView = useMutation({
    mutationFn: async ({ id, ...body }: UpdateViewRequest & { id: string }) =>
      (await updateView({ path: { view_id: id }, body, throwOnError: true })).data,
    // A view shows at once as it was changed, and the rows load again for its filters.
    onMutate: ({ id, ...body }) => {
      client.setQueryData<DatabaseResponse>(databaseKey(databaseId), (data) =>
        data
          ? {
              ...data,
              views: data.views.map((view: ViewResponse) =>
                view.id === id
                  ? {
                      ...view,
                      ...(body.name ? { name: body.name } : {}),
                      ...(body.type ? { type: body.type } : {}),
                      ...(body.config ? { config: body.config } : {}),
                    }
                  : view,
              ),
            }
          : data,
      );
    },
    onSettled: () => client.invalidateQueries({ queryKey: databaseKey(databaseId) }),
    onError: toastError,
  });
  const removeView = useMutation({
    mutationFn: (id: string) => deleteView({ path: { view_id: id }, throwOnError: true }),
    onSuccess: refresh,
    onError: toastError,
  });

  return { addProperty, changeProperty, removeProperty, addView, changeView, removeView };
}

/** Rows and their values. */
export function useRowActions(databaseId: string) {
  const client = useQueryClient();
  const askAboutConflict = useValueConflict((state) => state.ask);

  const addRow = useMutation({
    mutationFn: async (body: Omit<CreateRowRequest, "id">) =>
      (
        await createRow({
          path: { database_id: databaseId },
          body: { id: crypto.randomUUID(), ...body },
          throwOnError: true,
        })
      ).data,
    onSuccess: async (row) => {
      client.setQueryData(getRowQueryKey({ path: { row_id: row.id } }), row);
      await refreshRows(client, databaseId);
    },
    onError: toastError,
  });

  const changeValue = useMutation({
    mutationFn: async ({
      row,
      propertyId,
      value,
    }: {
      row: RowResponse;
      propertyId: string;
      value: unknown;
      isTitle?: boolean;
    }) => saveValue(row, propertyId, value),
    onMutate: ({ row, propertyId, value, isTitle }) => {
      const values = { ...row.values };
      if (value === null || (Array.isArray(value) && value.length === 0)) delete values[propertyId];
      else values[propertyId] = value;
      placeRow(client, { ...row, values, title: isTitle ? String(value ?? "") : row.title });
    },
    onSuccess: async (row) => {
      placeRow(client, row);
      // Other rows may show new rollups, and this one may now be in another group.
      await refreshRows(client, databaseId);
    },
    onError: async (error, { row, propertyId, value }) => {
      if (getProblem(error)?.status !== 412) {
        toastError(error);
        await refreshRows(client, databaseId);
        return;
      }
      // Their change, and the version to replace it with this one.
      const latest = (await getRow({ path: { row_id: row.id }, throwOnError: true })).data;
      placeRow(client, latest);
      await refreshRows(client, databaseId);
      askAboutConflict({
        useMine: async () => {
          placeRow(client, await saveValue(latest, propertyId, value));
          await refreshRows(client, databaseId);
        },
      });
    },
  });

  return { addRow, changeValue };
}
