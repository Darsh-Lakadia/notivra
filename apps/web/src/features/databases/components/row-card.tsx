"use client";

import Link from "next/link";

import { fileUrl } from "@/features/files";
import { COVER_PRESETS, PageIcon, pageHref } from "@/features/pages";
import { useWorkspace } from "@/features/workspaces";
import { cn } from "@/lib/utils";

import type { Property, Row } from "../utils/properties";

import { CellValue } from "./cell-value";

interface RowCardProps {
  row: Row;
  /** The values on the card, without the title. */
  properties: Property[];
  cover?: "none" | "small" | "medium" | "large";
  className?: string;
}

const COVER_HEIGHT = { none: 0, small: 80, medium: 128, large: 192 };

/** A row on a board or in a gallery. It opens the row's page. */
export function RowCard({ row, properties, cover = "none", className }: RowCardProps) {
  const { id: workspaceId } = useWorkspace();
  const hasCover = cover !== "none";
  const background = row.cover_file_id
    ? {
        backgroundImage: `url(${fileUrl(row.cover_file_id)})`,
        backgroundPosition: `center ${row.cover_position}%`,
      }
    : row.cover_preset
      ? { background: COVER_PRESETS[row.cover_preset as keyof typeof COVER_PRESETS] }
      : undefined;

  return (
    <Link
      href={pageHref(workspaceId, row.id)}
      draggable={false}
      className={cn(
        "flex flex-col overflow-hidden rounded-md border bg-card text-card-foreground shadow-xs outline-none hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring",
        className,
      )}
    >
      {hasCover && (
        <div
          aria-hidden
          className="bg-muted bg-cover"
          style={{ height: COVER_HEIGHT[cover], ...background }}
        />
      )}
      <div className="flex flex-col gap-1.5 p-2.5">
        <span className="flex min-w-0 items-center gap-1.5 text-sm font-medium">
          {(row.icon ?? row.icon_file_id) && (
            <PageIcon icon={row.icon} fileId={row.icon_file_id} className="size-4 text-sm" />
          )}
          <span className="truncate">{row.title || "Untitled"}</span>
        </span>
        {properties.map((property) =>
          row.values[property.id] === undefined && !row.errors[property.id] ? null : (
            <div key={property.id} className="flex min-w-0" title={property.name}>
              <CellValue property={property} row={row} wrap workspaceId={workspaceId} />
            </div>
          ),
        )}
      </div>
    </Link>
  );
}
