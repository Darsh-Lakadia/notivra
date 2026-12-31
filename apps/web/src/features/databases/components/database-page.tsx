"use client";

import { isEditable, usePage } from "@/features/pages";

import { DatabaseView } from "./database-view";
import { RowProperties } from "./row-properties";

/** A database that is a page of its own. */
export function DatabasePage({ pageId }: { pageId: string }) {
  const page = usePage(pageId);
  return (
    <div className="mt-6">
      <DatabaseView databaseId={pageId} editable={isEditable(page)} />
    </div>
  );
}

/** The values of a row, on the row's page. */
export function RowPanel({ pageId }: { pageId: string }) {
  const page = usePage(pageId);
  if (page.kind !== "row" || !page.parent_id) return null;
  return <RowProperties rowId={pageId} databaseId={page.parent_id} editable={isEditable(page)} />;
}
