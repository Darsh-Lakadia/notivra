"use client";

import { Check } from "lucide-react";
import { type ReactNode, useState } from "react";

import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";
import { useWorkspace } from "@/features/workspaces";
import { cn } from "@/lib/utils";

import { useRowActions } from "../hooks/use-database-actions";
import { isComputed, type Property, type Row } from "../utils/properties";

import { CellEditor } from "./cell-editor";
import { CellValue } from "./cell-value";

interface CellProps {
  databaseId: string;
  property: Property;
  row: Row;
  editable: boolean;
  wrap?: boolean;
  className?: string;
  style?: React.CSSProperties;
  /** Shown instead of nothing when the value is empty, as on a row page. */
  placeholder?: string;
  /** Next to the value, such as the button that opens a row. */
  children?: ReactNode;
}

/** A value that opens its editor when clicked. */
export function Cell({
  databaseId,
  property,
  row,
  editable,
  wrap,
  className,
  style,
  placeholder,
  children,
}: CellProps) {
  const { id: workspaceId } = useWorkspace();
  const [open, setOpen] = useState(false);
  const { changeValue } = useRowActions(databaseId);
  const canChange = editable && !isComputed(property);
  const change = (value: unknown) =>
    changeValue.mutate({ row, propertyId: property.id, value, isTitle: property.type === "title" });
  const empty =
    property.type === "title"
      ? !row.title
      : row.values[property.id] === undefined && !row.errors[property.id];

  if (property.type === "checkbox") {
    const checked = row.values[property.id] === true;
    return (
      <div className={cn("flex items-center", className)} style={style}>
        <button
          type="button"
          role="checkbox"
          aria-checked={checked}
          aria-label={property.name}
          disabled={!canChange}
          onClick={() => change(!checked)}
          className={cn(
            "grid size-4 place-items-center rounded-[3px] border border-foreground/30 outline-none focus-visible:ring-2 focus-visible:ring-ring",
            checked && "border-primary bg-primary text-primary-foreground",
          )}
        >
          {checked && <Check className="size-3" strokeWidth={3} />}
        </button>
      </div>
    );
  }

  const content = (
    <>
      <CellValue property={property} row={row} wrap={wrap} workspaceId={workspaceId} />
      {empty && placeholder && <span className="text-sm text-muted-foreground">{placeholder}</span>}
      {children}
    </>
  );
  if (!canChange) {
    return (
      <div className={cn("flex min-w-0 items-center gap-1", className)} style={style}>
        {content}
      </div>
    );
  }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverAnchor asChild>
        <div
          role="button"
          tabIndex={0}
          aria-label={`${property.name}: change`}
          style={style}
          onClick={() => setOpen(true)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && event.target === event.currentTarget) {
              event.preventDefault();
              setOpen(true);
            }
          }}
          className={cn(
            "flex min-w-0 cursor-pointer items-center gap-1 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
            className,
          )}
        >
          {content}
        </div>
      </PopoverAnchor>
      <PopoverContent
        align="start"
        sideOffset={4}
        className="w-80 p-0"
        onOpenAutoFocus={(event) => event.preventDefault()}
      >
        <CellEditor
          databaseId={databaseId}
          property={property}
          row={row}
          onChange={change}
          onDone={() => setOpen(false)}
        />
      </PopoverContent>
    </Popover>
  );
}
