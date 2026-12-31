"use client";

import { DndContext, type DragEndEvent, useDraggable, useDroppable } from "@dnd-kit/core";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { pageHref, useDragSensors } from "@/features/pages";
import { useWorkspace } from "@/features/workspaces";
import { cn } from "@/lib/utils";

import { useRowActions } from "../hooks/use-database-actions";
import { useRows } from "../queries";
import {
  type DateValue,
  dayString,
  isDateValue,
  type Property,
  type Row,
  toDate,
} from "../utils/properties";
import { toQuery, type View, withConditions } from "../utils/views";

interface CalendarViewProps {
  databaseId: string;
  view: View;
  properties: Property[];
  editable: boolean;
  search: string;
}

type Mode = "month" | "week";

const DAY = 86_400_000;
const WEEKDAYS = Array.from({ length: 7 }, (_, index) =>
  new Date(2024, 0, 1 + index).toLocaleDateString(undefined, { weekday: "short" }),
);

/** Weeks start on Monday. */
function startOfWeek(date: Date): Date {
  const start = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  start.setDate(start.getDate() - ((start.getDay() + 6) % 7));
  return start;
}

const addDays = (date: Date, days: number) =>
  new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);

function daysShown(anchor: Date, mode: Mode): Date[] {
  const first =
    mode === "week"
      ? startOfWeek(anchor)
      : startOfWeek(new Date(anchor.getFullYear(), anchor.getMonth(), 1));
  return Array.from({ length: mode === "week" ? 7 : 42 }, (_, index) => addDays(first, index));
}

/** Moves a date by whole days, and its end with it. */
function moveDate(value: DateValue, days: number): DateValue {
  const shift = (moment: string | null | undefined) => {
    if (!moment) return moment;
    if (moment.length === 10) return dayString(addDays(toDate(moment), days));
    return new Date(new Date(moment).getTime() + days * DAY).toISOString();
  };
  return { start: shift(value.start)!, end: shift(value.end), has_time: value.has_time };
}

export function CalendarView({
  databaseId,
  view,
  properties,
  editable,
  search,
}: CalendarViewProps) {
  const dateProperty =
    properties.find((item) => item.id === view.config.date_property_id && item.type === "date") ??
    properties.find((item) => item.type === "date");
  const [mode, setMode] = useState<Mode>("month");
  const [anchor, setAnchor] = useState(() => new Date());
  const days = daysShown(anchor, mode);
  const first = days[0]!;
  const last = days.at(-1)!;

  const query = withConditions(
    { ...toQuery(view, search), limit: 200 },
    dateProperty
      ? [
          {
            property_id: dateProperty.id,
            operator: "on_or_after",
            value: dayString(addDays(first, -31)),
          },
          { property_id: dateProperty.id, operator: "on_or_before", value: dayString(last) },
        ]
      : [],
  );
  const rows = useRows(databaseId, query, Boolean(dateProperty));
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = rows;
  // A calendar shows every row of its weeks, so the parts load one after another.
  useEffect(() => {
    if (hasNextPage && !isFetchingNextPage) void fetchNextPage();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);
  const { changeValue, addRow } = useRowActions(databaseId);
  const sensors = useDragSensors();

  if (!dateProperty) {
    return (
      <p className="border-t px-2 py-6 text-sm text-muted-foreground">
        A calendar places rows by a date property. Add one to use this view.
      </p>
    );
  }

  const byDay = new Map<string, Row[]>();
  for (const row of rows.rows) {
    const value = row.values[dateProperty.id];
    if (!isDateValue(value)) continue;
    const start = toDate(value.start);
    const end = value.end ? toDate(value.end) : start;
    for (
      let day = new Date(start.getFullYear(), start.getMonth(), start.getDate());
      day <= end && day <= last;
      day = addDays(day, 1)
    ) {
      if (day < first) continue;
      const key = dayString(day);
      byDay.set(key, [...(byDay.get(key) ?? []), row]);
    }
  }

  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (!over) return;
    const { row, day } = active.data.current as { row: Row; day: string };
    const value = row.values[dateProperty.id];
    if (!isDateValue(value) || over.id === day) return;
    const days = Math.round((toDate(String(over.id)).getTime() - toDate(day).getTime()) / DAY);
    changeValue.mutate({ row, propertyId: dateProperty.id, value: moveDate(value, days) });
  };
  const today = dayString(new Date());
  const step = (direction: number) =>
    setAnchor((date) =>
      mode === "week"
        ? addDays(date, direction * 7)
        : new Date(date.getFullYear(), date.getMonth() + direction, 1),
    );

  return (
    <div className="flex flex-col border-t pt-2">
      <div className="mb-2 flex items-center gap-1">
        <h3 className="mr-auto text-sm font-semibold">
          {anchor.toLocaleDateString(undefined, { month: "long", year: "numeric" })}
        </h3>
        <div className="flex rounded-md border p-0.5 text-sm" role="group" aria-label="Show">
          {(["month", "week"] as const).map((item) => (
            <button
              key={item}
              type="button"
              aria-pressed={mode === item}
              onClick={() => setMode(item)}
              className="rounded px-2 py-0.5 text-muted-foreground aria-pressed:bg-accent aria-pressed:text-foreground"
            >
              {item === "month" ? "Month" : "Week"}
            </button>
          ))}
        </div>
        <Button variant="ghost" size="icon-sm" aria-label="Earlier" onClick={() => step(-1)}>
          <ChevronLeft />
        </Button>
        <Button variant="ghost" size="sm" className="h-7" onClick={() => setAnchor(new Date())}>
          Today
        </Button>
        <Button variant="ghost" size="icon-sm" aria-label="Later" onClick={() => step(1)}>
          <ChevronRight />
        </Button>
      </div>
      <DndContext sensors={sensors} onDragEnd={onDragEnd}>
        <div
          className="grid grid-cols-7 border-t border-l text-sm"
          role="grid"
          aria-label={view.name}
        >
          {WEEKDAYS.map((weekday) => (
            <div
              key={weekday}
              role="columnheader"
              className="border-r border-b px-2 py-1 text-xs text-muted-foreground"
            >
              {weekday}
            </div>
          ))}
          {days.map((day) => {
            const key = dayString(day);
            return (
              <CalendarDay
                key={key}
                day={day}
                dayKey={key}
                rows={byDay.get(key) ?? []}
                isToday={key === today}
                outside={mode === "month" && day.getMonth() !== anchor.getMonth()}
                tall={mode === "week"}
                editable={editable}
                onAdd={() => addRow.mutate({ values: { [dateProperty.id]: { start: key } } })}
              />
            );
          })}
        </div>
      </DndContext>
    </div>
  );
}

function CalendarDay({
  day,
  dayKey,
  rows,
  isToday,
  outside,
  tall,
  editable,
  onAdd,
}: {
  day: Date;
  dayKey: string;
  rows: Row[];
  isToday: boolean;
  outside: boolean;
  tall: boolean;
  editable: boolean;
  onAdd: () => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: dayKey });
  return (
    <div
      ref={setNodeRef}
      role="gridcell"
      aria-label={day.toLocaleDateString(undefined, { dateStyle: "full" })}
      className={cn(
        "group/day flex flex-col gap-0.5 border-r border-b p-1",
        tall ? "min-h-72" : "min-h-28",
        outside && "bg-muted/40 text-muted-foreground",
        isOver && "bg-accent",
      )}
    >
      <div className="flex items-center justify-between">
        {editable ? (
          <button
            type="button"
            aria-label="New row on this day"
            onClick={onAdd}
            className="grid size-5 place-items-center rounded text-muted-foreground opacity-0 group-hover/day:opacity-100 hover:bg-accent focus-visible:opacity-100"
          >
            <Plus className="size-3.5" />
          </button>
        ) : (
          <span />
        )}
        <span
          className={cn(
            "grid size-6 place-items-center rounded-full text-xs tabular-nums",
            isToday && "bg-primary font-semibold text-primary-foreground",
          )}
        >
          {day.getDate()}
        </span>
      </div>
      {rows.map((row) => (
        <CalendarItem key={row.id} row={row} day={dayKey} editable={editable} />
      ))}
    </div>
  );
}

function CalendarItem({ row, day, editable }: { row: Row; day: string; editable: boolean }) {
  const { id: workspaceId } = useWorkspace();
  const { setNodeRef, attributes, listeners, transform, isDragging } = useDraggable({
    id: `${row.id}:${day}`,
    data: { row, day },
    disabled: !editable,
  });
  return (
    <Link
      ref={setNodeRef}
      {...attributes}
      {...listeners}
      href={pageHref(workspaceId, row.id)}
      draggable={false}
      style={transform ? { transform: `translate(${transform.x}px, ${transform.y}px)` } : undefined}
      className={cn(
        "truncate rounded-[4px] border bg-card px-1.5 py-0.5 text-xs shadow-xs outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring",
        isDragging && "relative z-10 shadow-md",
      )}
    >
      {row.title || "Untitled"}
    </Link>
  );
}
