"use client";

import {
  DndContext,
  type DragEndEvent,
  DragOverlay,
  type DragStartEvent,
  useDraggable,
  useDroppable,
} from "@dnd-kit/core";
import { Plus } from "lucide-react";
import { useState } from "react";

import { PersonAvatar } from "@/components/shared/person-avatar";
import { Button } from "@/components/ui/button";
import { useDragSensors } from "@/features/pages";
import { cn } from "@/lib/utils";

import { useRowActions } from "../hooks/use-database-actions";
import { useGroups, useRows } from "../queries";
import { GROUPABLE, type Property, type Row } from "../utils/properties";
import { toQuery, type View, visibleProperties } from "../utils/views";

import { OptionTag } from "./cell-value";
import { RowCard } from "./row-card";

interface BoardViewProps {
  databaseId: string;
  view: View;
  properties: Property[];
  editable: boolean;
  search: string;
}

type GroupValue = string | boolean | null;

interface Column {
  key: string;
  value: GroupValue;
  /** For people who cannot see the column. */
  name: string;
  label: React.ReactNode;
}

const keyOf = (value: GroupValue) => (value === null ? "none" : String(value));

/** What a row gets when it is dropped in a column. */
function valueFor(property: Property, value: GroupValue): unknown {
  if (property.type === "person") return value === null ? [] : [value];
  if (property.type === "checkbox") return value === true;
  return value;
}

export function BoardView({ databaseId, view, properties, editable, search }: BoardViewProps) {
  const groupBy =
    properties.find((item) => item.id === view.config.group_by && GROUPABLE.includes(item.type)) ??
    properties.find((item) => GROUPABLE.includes(item.type));
  const query = toQuery(view, search);
  const groups = useGroups(
    databaseId,
    groupBy ? { property_id: groupBy.id, filter: query.filter, search: query.search } : null,
  );
  const { changeValue } = useRowActions(databaseId);
  const sensors = useDragSensors();
  const [dragging, setDragging] = useState<Row | null>(null);

  if (!groupBy) {
    return (
      <p className="border-t px-2 py-6 text-sm text-muted-foreground">
        A board groups rows by a select, person or checkbox property. Add one to use this view.
      </p>
    );
  }

  const counts = new Map((groups.data ?? []).map((group) => [keyOf(group.value), group.count]));
  const columns = columnsOf(groupBy, groups.data ?? []);
  const shown = visibleProperties(view, properties).filter(
    (item) => item.type !== "title" && item.id !== groupBy.id,
  );

  const onDragStart = ({ active }: DragStartEvent) =>
    setDragging((active.data.current as { row: Row } | undefined)?.row ?? null);
  const onDragEnd = ({ active, over }: DragEndEvent) => {
    setDragging(null);
    if (!over) return;
    const row = (active.data.current as { row: Row }).row;
    const target = columns.find((column) => column.key === over.id);
    const from = (active.data.current as { from: string }).from;
    if (!target || target.key === from) return;
    changeValue.mutate({ row, propertyId: groupBy.id, value: valueFor(groupBy, target.value) });
  };

  return (
    <DndContext sensors={sensors} onDragStart={onDragStart} onDragEnd={onDragEnd}>
      <div className="flex gap-3 overflow-x-auto border-t pt-3 pb-4">
        {columns.map((column) => (
          <BoardColumn
            key={column.key}
            databaseId={databaseId}
            view={view}
            properties={shown}
            groupBy={groupBy}
            column={column}
            count={counts.get(column.key) ?? 0}
            editable={editable}
            search={search}
          />
        ))}
      </div>
      <DragOverlay>
        {dragging && (
          <RowCard row={dragging} properties={shown} className="w-64 rotate-2 shadow-lg" />
        )}
      </DragOverlay>
    </DndContext>
  );
}

function columnsOf(property: Property, groups: { value: GroupValue }[]): Column[] {
  const none: Column = {
    key: "none",
    value: null,
    name: `No ${property.name}`,
    label: `No ${property.name}`,
  };
  if (property.type === "select") {
    return [
      none,
      ...property.options.map((option) => ({
        key: option.id,
        value: option.id,
        name: option.name,
        label: <OptionTag name={option.name} color={option.color} />,
      })),
    ];
  }
  if (property.type === "checkbox") {
    return [
      { key: "false", value: false, name: "Unchecked", label: "Unchecked" },
      { key: "true", value: true, name: "Checked", label: "Checked" },
    ];
  }
  // People: whoever has rows.
  return [
    none,
    ...groups
      .filter((group): group is { value: string } => typeof group.value === "string")
      .map((group) => ({
        key: group.value,
        value: group.value,
        name: group.value,
        label: group.value,
      })),
  ];
}

function BoardColumn({
  databaseId,
  view,
  properties,
  groupBy,
  column,
  count,
  editable,
  search,
}: {
  databaseId: string;
  view: View;
  properties: Property[];
  groupBy: Property;
  column: Column;
  count: number;
  editable: boolean;
  search: string;
}) {
  const rows = useRows(
    databaseId,
    toQuery(view, search, { group: { property_id: groupBy.id, value: column.value }, limit: 25 }),
  );
  const { addRow } = useRowActions(databaseId);
  const { setNodeRef, isOver } = useDroppable({ id: column.key });
  const person =
    groupBy.type === "person" &&
    column.value !== null &&
    rows.rows[0]?.people?.[String(column.value)];

  return (
    <section
      ref={setNodeRef}
      aria-label={person ? person.display_name : column.name}
      className={cn(
        "flex w-64 shrink-0 flex-col gap-1.5 rounded-md p-1 transition-colors",
        isOver && "bg-accent/60",
      )}
    >
      <header className="flex h-7 items-center gap-2 px-1 text-sm">
        {person ? (
          <span className="flex items-center gap-1.5">
            <PersonAvatar
              person={{
                id: String(column.value),
                display_name: person.display_name,
                avatar_id: person.avatar_id,
              }}
              className="size-5"
            />
            {person.display_name}
          </span>
        ) : (
          <span className="truncate font-medium">{column.label}</span>
        )}
        <span className="text-muted-foreground tabular-nums">{count}</span>
      </header>
      {rows.rows.map((row) => (
        <DraggableCard
          key={row.id}
          row={row}
          properties={properties}
          editable={editable}
          from={column.key}
        />
      ))}
      {rows.hasNextPage && (
        <Button
          variant="ghost"
          size="sm"
          className="justify-start text-muted-foreground"
          disabled={rows.isFetchingNextPage}
          onClick={() => rows.fetchNextPage()}
        >
          Load more
        </Button>
      )}
      {editable && (
        <Button
          variant="ghost"
          size="sm"
          className="justify-start text-muted-foreground"
          disabled={addRow.isPending}
          onClick={() =>
            addRow.mutate({
              values:
                column.value === null || column.value === false
                  ? {}
                  : { [groupBy.id]: valueFor(groupBy, column.value) },
            })
          }
        >
          <Plus />
          New
        </Button>
      )}
    </section>
  );
}

function DraggableCard({
  row,
  properties,
  editable,
  from,
}: {
  row: Row;
  properties: Property[];
  editable: boolean;
  from: string;
}) {
  const { setNodeRef, attributes, listeners, isDragging } = useDraggable({
    id: row.id,
    data: { row, from },
    disabled: !editable,
  });
  return (
    <div ref={setNodeRef} {...attributes} {...listeners} className={cn(isDragging && "opacity-40")}>
      <RowCard row={row} properties={properties} />
    </div>
  );
}
