"use client";

import { useVirtualizer } from "@tanstack/react-virtual";
import { Maximize2, Plus } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { pageHref } from "@/features/pages";
import { useWorkspace } from "@/features/workspaces";
import { cn } from "@/lib/utils";

import { useRowActions, useSchemaActions } from "../hooks/use-database-actions";
import { iconOf, type Property } from "../utils/properties";
import { MIN_WIDTH, setWidth, type View, visibleProperties, widthOf } from "../utils/views";

import { Cell } from "./cell";
import { PropertyDialog } from "./property-dialog";
import { PropertyMenu } from "./property-menu";
import type { RowsState } from "./view-body";

const ROW_HEIGHT = 34;
const ADD_COLUMN = 44;

interface TableViewProps {
  databaseId: string;
  view: View;
  properties: Property[];
  editable: boolean;
  rows: RowsState;
  /** Inside a page the table is shorter, so the page still scrolls past it. */
  inline: boolean;
}

export function TableView({
  databaseId,
  view,
  properties,
  editable,
  rows,
  inline,
}: TableViewProps) {
  const { id: workspaceId } = useWorkspace();
  const { addRow } = useRowActions(databaseId);
  const { changeView } = useSchemaActions(databaseId);
  const [adding, setAdding] = useState(false);
  const [resizing, setResizing] = useState<{ id: string; width: number } | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const columns = visibleProperties(view, properties);
  const width = (property: Property) =>
    resizing?.id === property.id ? resizing.width : widthOf(view, property);
  const wrap = view.config.wrap_cells ?? false;

  // eslint-disable-next-line react-hooks/incompatible-library -- nothing here is memoized
  const rowVirtualizer = useVirtualizer({
    count: rows.list.length,
    getScrollElement: () => scroller.current,
    estimateSize: () => ROW_HEIGHT,
    overscan: 12,
    getItemKey: (index) => rows.list[index]!.id,
  });
  const columnVirtualizer = useVirtualizer({
    horizontal: true,
    count: columns.length,
    getScrollElement: () => scroller.current,
    estimateSize: (index) => width(columns[index]!),
    overscan: 3,
    getItemKey: (index) => columns[index]!.id,
  });
  useEffect(
    () => columnVirtualizer.measure(),
    [columnVirtualizer, resizing, view.config.properties],
  );

  const items = rowVirtualizer.getVirtualItems();
  const last = items.at(-1);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = rows;
  useEffect(() => {
    if (last && last.index >= rows.list.length - 10 && hasNextPage && !isFetchingNextPage) {
      void fetchNextPage();
    }
  }, [last, rows.list.length, hasNextPage, isFetchingNextPage, fetchNextPage]);

  const totalWidth = columnVirtualizer.getTotalSize() + ADD_COLUMN;
  const startResize = (property: Property, event: React.PointerEvent) => {
    event.preventDefault();
    event.stopPropagation();
    const startX = event.clientX;
    const startWidth = width(property);
    let latest = startWidth;
    const move = (moveEvent: PointerEvent) => {
      latest = Math.max(MIN_WIDTH, startWidth + moveEvent.clientX - startX);
      setResizing({ id: property.id, width: latest });
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      if (latest !== startWidth) {
        changeView.mutate(
          { id: view.id, config: setWidth(view, properties, property.id, latest) },
          { onSettled: () => setResizing(null) },
        );
      } else {
        setResizing(null);
      }
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  return (
    <div className="flex flex-col">
      <div
        ref={scroller}
        role="grid"
        aria-label={view.name}
        aria-rowcount={rows.list.length + 1}
        className={cn(
          "relative overflow-auto border-t",
          inline ? "max-h-[28rem]" : "max-h-[calc(100dvh-15rem)]",
        )}
      >
        <div style={{ width: totalWidth }} className="relative">
          {/* Header */}
          <div
            role="row"
            className="sticky top-0 z-10 flex h-[34px] border-b bg-background text-sm text-muted-foreground"
            style={{ width: totalWidth }}
          >
            {columnVirtualizer.getVirtualItems().map((column) => {
              const property = columns[column.index]!;
              const Icon = iconOf(property.type);
              return (
                <div
                  key={column.key}
                  role="columnheader"
                  className="group/header absolute top-0 flex h-full items-center border-r last:border-r-0"
                  style={{ left: column.start, width: column.size }}
                >
                  <PropertyMenu
                    databaseId={databaseId}
                    properties={properties}
                    property={property}
                    view={view}
                    editable={editable}
                  >
                    <button
                      type="button"
                      className="flex h-full min-w-0 flex-1 items-center gap-1.5 px-2 text-left outline-none hover:bg-accent focus-visible:bg-accent"
                    >
                      <Icon className="size-4 shrink-0" />
                      <span className="truncate">{property.name}</span>
                    </button>
                  </PropertyMenu>
                  {editable && (
                    <div
                      role="separator"
                      aria-orientation="vertical"
                      aria-label={`Resize ${property.name}`}
                      onPointerDown={(event) => startResize(property, event)}
                      className="absolute top-0 -right-1 z-10 h-full w-2 cursor-col-resize opacity-0 group-hover/header:opacity-60 hover:opacity-100"
                    >
                      <div className="mx-auto h-full w-0.5 bg-primary" />
                    </div>
                  )}
                </div>
              );
            })}
            {editable && (
              <button
                type="button"
                aria-label="Add a property"
                title="Add a property"
                onClick={() => setAdding(true)}
                className="absolute top-0 grid h-full place-items-center hover:bg-accent"
                style={{ left: columnVirtualizer.getTotalSize(), width: ADD_COLUMN }}
              >
                <Plus className="size-4" />
              </button>
            )}
          </div>

          {/* Rows */}
          <div className="relative" style={{ height: rowVirtualizer.getTotalSize() }}>
            {items.map((item) => {
              const row = rows.list[item.index]!;
              return (
                <div
                  key={item.key}
                  role="row"
                  data-index={item.index}
                  ref={wrap ? rowVirtualizer.measureElement : undefined}
                  className="group/row absolute left-0 flex border-b hover:bg-accent/40"
                  style={{
                    transform: `translateY(${item.start}px)`,
                    width: totalWidth,
                    minHeight: ROW_HEIGHT,
                  }}
                >
                  {columnVirtualizer.getVirtualItems().map((column) => {
                    const property = columns[column.index]!;
                    return (
                      <Cell
                        key={column.key}
                        databaseId={databaseId}
                        property={property}
                        row={row}
                        editable={editable}
                        wrap={wrap}
                        style={{ left: column.start, width: column.size }}
                        className={cn(
                          "absolute top-0 h-full border-r px-2",
                          wrap ? "py-1.5" : "overflow-hidden",
                          property.type === "title" && "font-medium",
                        )}
                      >
                        {property.type === "title" && (
                          <>
                            {!row.title && (
                              <span className="text-sm font-normal text-muted-foreground">
                                Untitled
                              </span>
                            )}
                            <Link
                              href={pageHref(workspaceId, row.id)}
                              onClick={(event) => event.stopPropagation()}
                              className="ml-auto flex shrink-0 items-center gap-1 rounded border bg-background px-1.5 py-0.5 text-xs font-normal text-muted-foreground opacity-0 group-hover/row:opacity-100 focus-visible:opacity-100"
                            >
                              <Maximize2 className="size-3" />
                              Open
                            </Link>
                          </>
                        )}
                      </Cell>
                    );
                  })}
                </div>
              );
            })}
          </div>
        </div>
        {rows.list.length === 0 && !rows.isPending && (
          <p className="px-2 py-6 text-sm text-muted-foreground">
            {rows.filtered ? "No rows match the filters." : "No rows yet."}
          </p>
        )}
      </div>
      <div className="flex items-center justify-between border-t">
        {editable ? (
          <Button
            variant="ghost"
            size="sm"
            className="justify-start rounded-none text-muted-foreground"
            disabled={addRow.isPending}
            onClick={() => addRow.mutate({})}
          >
            <Plus />
            New
          </Button>
        ) : (
          <span />
        )}
        <span className="px-2 text-xs text-muted-foreground tabular-nums">
          {rows.hasNextPage ? `${rows.list.length}+` : rows.list.length} rows
        </span>
      </div>
      <PropertyDialog
        databaseId={databaseId}
        properties={properties}
        open={adding}
        onOpenChange={setAdding}
      />
    </div>
  );
}
