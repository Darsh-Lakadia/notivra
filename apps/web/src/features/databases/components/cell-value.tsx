"use client";

import { ArrowUpRight, Check, FileText, X } from "lucide-react";
import Link from "next/link";

import { PersonAvatar } from "@/components/shared/person-avatar";
import { pageHref } from "@/features/pages";
import { cn } from "@/lib/utils";

import {
  formatDate,
  formatNumber,
  idsOf,
  isDateValue,
  type Property,
  type Row,
  valueKind,
} from "../utils/properties";

export function OptionTag({
  name,
  color,
  className,
  onRemove,
}: {
  name: string;
  color: string;
  className?: string;
  onRemove?: () => void;
}) {
  return (
    <span
      data-color={color}
      className={cn(
        "option-tag inline-flex max-w-full shrink-0 items-center gap-0.5 rounded-[3px] px-1.5 text-sm leading-5",
        className,
      )}
    >
      <span className="truncate">{name}</span>
      {onRemove && (
        <button
          type="button"
          aria-label={`Remove ${name}`}
          onClick={onRemove}
          className="-mr-1 rounded-sm opacity-60 hover:opacity-100"
        >
          <X className="size-3" />
        </button>
      )}
    </span>
  );
}

interface CellValueProps {
  property: Property;
  row: Row;
  /** In a table cell: one line. On a card or a row page: values may wrap. */
  wrap?: boolean;
  workspaceId: string;
}

/** A value as it is read, not changed. */
export function CellValue({ property, row, wrap = false, workspaceId }: CellValueProps) {
  const value = property.type === "title" ? row.title : row.values[property.id];
  const error = row.errors[property.id];
  const lines = wrap ? "flex-wrap" : "flex-nowrap overflow-hidden";

  if (error) {
    return (
      <span className="truncate text-sm text-destructive" title={error}>
        {error}
      </span>
    );
  }
  if (value === undefined || value === null || value === "") return null;

  switch (valueKind(property)) {
    case "title":
    case "text":
      return (
        <span className={cn("text-sm", wrap ? "whitespace-pre-wrap" : "truncate")}>
          {String(value)}
        </span>
      );
    case "number":
      return (
        <span className="ml-auto truncate text-sm tabular-nums">
          {typeof value === "number" ? formatNumber(value, property.config) : String(value)}
        </span>
      );
    case "select": {
      const option = property.options.find((item) => item.id === value);
      return option ? <OptionTag name={option.name} color={option.color} /> : null;
    }
    case "multi_select":
      return (
        <span className={cn("flex gap-1", lines)}>
          {idsOf(value).map((id) => {
            const option = property.options.find((item) => item.id === id);
            return option && <OptionTag key={id} name={option.name} color={option.color} />;
          })}
        </span>
      );
    case "date":
      return isDateValue(value) ? (
        <span className="truncate text-sm">{formatDate(value, property.config)}</span>
      ) : null;
    case "checkbox":
    case "boolean":
      return value === true ? <Checked /> : null;
    case "url":
      return (
        <a
          href={String(value)}
          target="_blank"
          rel="noopener noreferrer nofollow"
          onClick={(event) => event.stopPropagation()}
          className="truncate text-sm underline decoration-foreground/30 underline-offset-2"
        >
          {String(value).replace(/^https?:\/\//, "")}
        </a>
      );
    case "email":
      return (
        <a
          href={`mailto:${String(value)}`}
          onClick={(event) => event.stopPropagation()}
          className="truncate text-sm underline decoration-foreground/30 underline-offset-2"
        >
          {String(value)}
        </a>
      );
    case "person":
      return (
        <span className={cn("flex gap-2", lines)}>
          {idsOf(value).map((id) => {
            const person = row.people?.[id];
            const name = person?.display_name ?? "Former member";
            return (
              <span key={id} className="flex min-w-0 shrink-0 items-center gap-1.5 text-sm">
                <PersonAvatar
                  person={{ id, display_name: name, avatar_id: person?.avatar_id ?? null }}
                  className="size-5"
                />
                <span className="truncate">{name}</span>
              </span>
            );
          })}
        </span>
      );
    case "relation":
      return (
        <span className={cn("flex gap-2", lines)}>
          {idsOf(value).map((id) => (
            <Link
              key={id}
              href={pageHref(workspaceId, id)}
              onClick={(event) => event.stopPropagation()}
              className="flex min-w-0 shrink-0 items-center gap-1 text-sm underline decoration-foreground/20 underline-offset-2 hover:bg-accent"
            >
              <FileText className="size-3.5 text-muted-foreground" />
              <span className="truncate">{row.related?.[id] || "Untitled"}</span>
              <ArrowUpRight className="size-3 text-muted-foreground" />
            </Link>
          ))}
        </span>
      );
    case "list":
    case "formula":
    case "rollup":
      return <span className="truncate text-sm">{String(value)}</span>;
  }
}

function Checked() {
  return (
    <span className="grid size-4 place-items-center rounded-[3px] bg-primary text-primary-foreground">
      <Check className="size-3" strokeWidth={3} />
    </span>
  );
}
