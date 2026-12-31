"use client";

import { Plus } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { PageIcon, pageHref } from "@/features/pages";
import { useWorkspace } from "@/features/workspaces";

import { useRowActions } from "../hooks/use-database-actions";
import { useRows } from "../queries";
import type { Property, Row } from "../utils/properties";
import { toQuery, type View, visibleProperties } from "../utils/views";

import { BoardView } from "./board-view";
import { CalendarView } from "./calendar-view";
import { CellValue } from "./cell-value";
import { RowCard } from "./row-card";
import { TableView } from "./table-view";

export interface RowsState {
  list: Row[];
  isPending: boolean;
  hasNextPage: boolean;
  isFetchingNextPage: boolean;
  fetchNextPage: () => Promise<unknown>;
  /** Whether a filter or a search hides rows. */
  filtered: boolean;
}

interface ViewBodyProps {
  databaseId: string;
  view: View;
  properties: Property[];
  editable: boolean;
  search: string;
  inline: boolean;
}

export function ViewBody({
  databaseId,
  view,
  properties,
  editable,
  search,
  inline,
}: ViewBodyProps) {
  const listed = view.type === "table" || view.type === "list" || view.type === "gallery";
  const query = toQuery(view, search);
  const found = useRows(databaseId, query, listed);
  const rows: RowsState = {
    list: found.rows,
    isPending: found.isPending,
    hasNextPage: found.hasNextPage,
    isFetchingNextPage: found.isFetchingNextPage,
    fetchNextPage: found.fetchNextPage,
    filtered: Boolean(query.filter ?? query.search),
  };
  const shared = { databaseId, view, properties, editable };

  if (found.isError && listed) {
    return (
      <p className="border-t px-2 py-6 text-sm text-destructive">The rows could not be loaded.</p>
    );
  }
  switch (view.type) {
    case "board":
      return <BoardView {...shared} search={search} />;
    case "calendar":
      return <CalendarView {...shared} search={search} />;
    case "list":
      return <ListView {...shared} rows={rows} />;
    case "gallery":
      return <GalleryView {...shared} rows={rows} />;
    case "table":
      return <TableView {...shared} rows={rows} inline={inline} />;
  }
}

interface ListProps {
  databaseId: string;
  view: View;
  properties: Property[];
  editable: boolean;
  rows: RowsState;
}

function ListView({ databaseId, view, properties, editable, rows }: ListProps) {
  const { id: workspaceId } = useWorkspace();
  const shown = visibleProperties(view, properties).filter((item) => item.type !== "title");
  return (
    <div className="flex flex-col border-t">
      <ul className="flex flex-col">
        {rows.list.map((row) => (
          <li key={row.id}>
            <Link
              href={pageHref(workspaceId, row.id)}
              className="flex min-h-9 items-center gap-3 rounded-sm px-2 py-1 outline-none hover:bg-accent/50 focus-visible:ring-2 focus-visible:ring-ring"
            >
              <PageIcon icon={row.icon} fileId={row.icon_file_id} className="text-sm" />
              <span className="min-w-0 flex-1 truncate text-sm font-medium">
                {row.title || "Untitled"}
              </span>
              <span className="flex max-w-[60%] shrink-0 items-center gap-3 overflow-hidden">
                {shown.map((property) => (
                  <span key={property.id} className="flex max-w-48 min-w-0" title={property.name}>
                    <CellValue property={property} row={row} workspaceId={workspaceId} />
                  </span>
                ))}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <Footer databaseId={databaseId} editable={editable} rows={rows} />
    </div>
  );
}

function GalleryView({ databaseId, view, properties, editable, rows }: ListProps) {
  const shown = visibleProperties(view, properties).filter((item) => item.type !== "title");
  const size = view.config.card_size ?? "medium";
  const columns = {
    small: "grid-cols-[repeat(auto-fill,minmax(10rem,1fr))]",
    medium: "grid-cols-[repeat(auto-fill,minmax(14rem,1fr))]",
    large: "grid-cols-[repeat(auto-fill,minmax(20rem,1fr))]",
  }[size];
  return (
    <div className="flex flex-col border-t pt-3">
      <div className={`grid gap-3 ${columns}`}>
        {rows.list.map((row) => (
          <RowCard
            key={row.id}
            row={row}
            properties={shown}
            cover={view.config.show_cover === false ? "none" : size}
          />
        ))}
      </div>
      <Footer databaseId={databaseId} editable={editable} rows={rows} />
    </div>
  );
}

function Footer({
  databaseId,
  editable,
  rows,
}: {
  databaseId: string;
  editable: boolean;
  rows: RowsState;
}) {
  const { addRow } = useRowActions(databaseId);
  return (
    <div className="mt-1 flex items-center gap-2">
      {editable && (
        <Button
          variant="ghost"
          size="sm"
          className="justify-start text-muted-foreground"
          disabled={addRow.isPending}
          onClick={() => addRow.mutate({})}
        >
          <Plus />
          New
        </Button>
      )}
      {rows.hasNextPage && (
        <Button
          variant="ghost"
          size="sm"
          className="text-muted-foreground"
          disabled={rows.isFetchingNextPage}
          onClick={() => rows.fetchNextPage()}
        >
          Load more
        </Button>
      )}
      {rows.list.length === 0 && !rows.isPending && (
        <span className="text-sm text-muted-foreground">
          {rows.filtered ? "No rows match the filters." : "No rows yet."}
        </span>
      )}
    </div>
  );
}
