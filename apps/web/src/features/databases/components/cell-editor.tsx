"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, FileText, Plus, X } from "lucide-react";
import { useState } from "react";

import { PersonAvatar } from "@/components/shared/person-avatar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { canSeeMembers, useWorkspace } from "@/features/workspaces";
import { listMembersOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import { cn } from "@/lib/utils";

import { useSchemaActions } from "../hooks/use-database-actions";
import { useRows } from "../queries";
import {
  type DateValue,
  dayString,
  idsOf,
  isDateValue,
  nextColor,
  type Property,
  type Row,
} from "../utils/properties";

import { OptionTag } from "./cell-value";

interface CellEditorProps {
  databaseId: string;
  property: Property;
  row: Row;
  onChange: (value: unknown) => void;
  onDone: () => void;
}

/** The editor that a cell opens, chosen by the property's type. */
export function CellEditor(props: CellEditorProps) {
  switch (props.property.type) {
    case "select":
    case "multi_select":
      return <OptionEditor {...props} />;
    case "date":
      return <DateEditor {...props} />;
    case "person":
      return <PersonEditor {...props} />;
    case "relation":
      return <RelationEditor {...props} />;
    case "number":
      return <TextEditor {...props} kind="number" />;
    case "title":
    case "text":
    case "url":
    case "email":
    case "checkbox":
    case "formula":
    case "rollup":
      return <TextEditor {...props} kind="text" />;
  }
}

function TextEditor({
  property,
  row,
  onChange,
  onDone,
  kind,
}: CellEditorProps & { kind: "text" | "number" }) {
  const current = property.type === "title" ? row.title : row.values[property.id];
  const [draft, setDraft] = useState(
    current === undefined || current === null ? "" : String(current),
  );
  const save = () => {
    const text = draft.trim();
    if (kind === "number") {
      const number = text === "" ? null : Number(text.replace(",", "."));
      if (number !== null && Number.isNaN(number)) return onDone();
      if (number !== (current ?? null)) onChange(number);
    } else if (draft !== (current ?? "")) {
      onChange(property.type === "title" ? draft : draft === "" ? null : draft);
    }
    onDone();
  };
  const multiline = property.type === "text";
  const shared = {
    autoFocus: true,
    value: draft,
    "aria-label": property.name,
    onBlur: save,
    onKeyDown: (event: React.KeyboardEvent) => {
      if (event.key === "Enter" && !(multiline && event.shiftKey)) {
        event.preventDefault();
        save();
      }
      if (event.key === "Escape") onDone();
    },
  };
  if (multiline) {
    return (
      <textarea
        {...shared}
        rows={3}
        onChange={(event) => setDraft(event.target.value)}
        className="w-full resize-y bg-transparent p-2 text-sm outline-none"
      />
    );
  }
  return (
    <input
      {...shared}
      type={property.type === "email" ? "email" : property.type === "url" ? "url" : "text"}
      inputMode={kind === "number" ? "decimal" : undefined}
      onChange={(event) => setDraft(event.target.value)}
      className="w-full bg-transparent p-2 text-sm outline-none"
    />
  );
}

function OptionEditor({ databaseId, property, row, onChange }: CellEditorProps) {
  const multiple = property.type === "multi_select";
  const selected = multiple ? idsOf(row.values[property.id]) : idsOf([row.values[property.id]]);
  const [query, setQuery] = useState("");
  const { changeProperty } = useSchemaActions(databaseId);
  const found = property.options.filter((option) =>
    option.name.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const exact = property.options.some(
    (option) => option.name.toLowerCase() === query.trim().toLowerCase(),
  );

  const choose = (id: string) => {
    if (multiple) {
      onChange(selected.includes(id) ? selected.filter((item) => item !== id) : [...selected, id]);
    } else {
      onChange(selected.includes(id) ? null : id);
    }
    setQuery("");
  };
  const create = () => {
    const name = query.trim();
    if (!name) return;
    // Not the callbacks of mutate(): they are skipped when the cell renders again in between,
    // which a new option makes it do.
    changeProperty
      .mutateAsync({
        id: property.id,
        options: [...property.options, { name, color: nextColor(property.options) }],
      })
      .then((changed) => {
        const option = changed.options.find((item) => item.name === name);
        if (option) choose(option.id);
      })
      // The mutation shows what went wrong.
      .catch(() => undefined);
  };

  return (
    <div className="flex flex-col">
      <div className="flex flex-wrap items-center gap-1 border-b p-2">
        {selected.map((id) => {
          const option = property.options.find((item) => item.id === id);
          if (!option) return null;
          return (
            <OptionTag
              key={id}
              name={option.name}
              color={option.color}
              onRemove={() => choose(id)}
            />
          );
        })}
        <input
          autoFocus
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            if (found[0] && (exact || found.length === 1)) choose(found[0].id);
            else create();
          }}
          placeholder={selected.length ? "" : "Search for an option…"}
          aria-label="Search options"
          className="min-w-24 flex-1 bg-transparent text-sm outline-none"
        />
      </div>
      <div className="max-h-64 overflow-y-auto p-1">
        <p className="px-2 py-1 text-xs text-muted-foreground">Select an option or create one</p>
        {found.map((option) => (
          <button
            key={option.id}
            type="button"
            onClick={() => choose(option.id)}
            className="flex w-full items-center gap-2 rounded-sm px-2 py-1 text-left hover:bg-accent"
          >
            <OptionTag name={option.name} color={option.color} />
            {selected.includes(option.id) && <Check className="ml-auto size-4" />}
          </button>
        ))}
        {query.trim() && !exact && (
          <button
            type="button"
            onClick={create}
            disabled={changeProperty.isPending}
            className="flex w-full items-center gap-2 rounded-sm px-2 py-1 text-left text-sm hover:bg-accent"
          >
            <Plus className="size-4 text-muted-foreground" />
            Create <OptionTag name={query.trim()} color={nextColor(property.options)} />
          </button>
        )}
      </div>
    </div>
  );
}

function DateEditor({ property, row, onChange }: CellEditorProps) {
  const current = row.values[property.id];
  const value: DateValue | null = isDateValue(current) ? current : null;
  const hasTime = value?.has_time ?? false;
  const hasEnd = Boolean(value?.end);
  const toInput = (moment: string | null | undefined) => {
    if (!moment) return "";
    if (!hasTime) return moment.slice(0, 10);
    const date = new Date(moment);
    return `${dayString(date)}T${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
  };
  const fromInput = (text: string, withTime: boolean) =>
    withTime ? new Date(text).toISOString() : text.slice(0, 10);
  const save = (next: Partial<DateValue>) => {
    const merged = {
      start: value?.start ?? dayString(new Date()),
      end: value?.end,
      has_time: hasTime,
      ...next,
    };
    onChange(merged);
  };
  const inputType = hasTime ? "datetime-local" : "date";

  return (
    <div className="flex w-64 flex-col gap-3 p-3 text-sm">
      <label className="flex flex-col gap-1">
        <span className="text-xs text-muted-foreground">{hasEnd ? "Start" : "Date"}</span>
        <Input
          type={inputType}
          autoFocus
          value={toInput(value?.start)}
          onChange={(event) =>
            event.target.value && save({ start: fromInput(event.target.value, hasTime) })
          }
        />
      </label>
      {hasEnd && (
        <label className="flex flex-col gap-1">
          <span className="text-xs text-muted-foreground">End</span>
          <Input
            type={inputType}
            value={toInput(value?.end)}
            onChange={(event) =>
              event.target.value && save({ end: fromInput(event.target.value, hasTime) })
            }
          />
        </label>
      )}
      <label className="flex items-center justify-between">
        End date
        <Switch
          checked={hasEnd}
          onCheckedChange={(checked) =>
            save({ end: checked ? (value?.start ?? dayString(new Date())) : null })
          }
        />
      </label>
      <label className="flex items-center justify-between">
        Include time
        <Switch
          checked={hasTime}
          onCheckedChange={(checked) => {
            const start = value?.start ?? dayString(new Date());
            const convert = (moment: string | null | undefined) =>
              moment
                ? checked
                  ? new Date(`${moment.slice(0, 10)}T09:00:00`).toISOString()
                  : dayString(new Date(moment))
                : moment;
            onChange({ start: convert(start), end: convert(value?.end), has_time: checked });
          }}
        />
      </label>
      {value && (
        <Button variant="ghost" size="sm" className="justify-start" onClick={() => onChange(null)}>
          <X />
          Clear
        </Button>
      )}
    </div>
  );
}

function PersonEditor({ property, row, onChange }: CellEditorProps) {
  const { id: workspaceId, role } = useWorkspace();
  const [query, setQuery] = useState("");
  const selected = idsOf(row.values[property.id]);
  const members = useQuery({
    ...listMembersOptions({
      path: { workspace_id: workspaceId },
      query: { q: query || undefined, limit: 20 },
    }),
    enabled: canSeeMembers(role),
  });
  const toggle = (id: string) =>
    onChange(selected.includes(id) ? selected.filter((item) => item !== id) : [...selected, id]);

  if (!canSeeMembers(role)) {
    return <p className="p-3 text-sm text-muted-foreground">Guests cannot choose people.</p>;
  }
  return (
    <div className="flex flex-col">
      <input
        autoFocus
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Search for a person…"
        aria-label="Search people"
        className="border-b bg-transparent p-2 text-sm outline-none"
      />
      <div className="max-h-64 overflow-y-auto p-1">
        {members.data?.data.map(({ user }) => (
          <button
            key={user.id}
            type="button"
            onClick={() => toggle(user.id)}
            className="flex w-full items-center gap-2 rounded-sm px-2 py-1 text-left text-sm hover:bg-accent"
          >
            <PersonAvatar person={user} className="size-5" />
            <span className="truncate">{user.display_name}</span>
            {selected.includes(user.id) && <Check className="ml-auto size-4" />}
          </button>
        ))}
        {members.data?.data.length === 0 && (
          <p className="px-2 py-1 text-sm text-muted-foreground">Nobody found</p>
        )}
      </div>
    </div>
  );
}

function RelationEditor({ property, row, onChange }: CellEditorProps) {
  const target = typeof property.config.database_id === "string" ? property.config.database_id : "";
  const [query, setQuery] = useState("");
  const selected = idsOf(row.values[property.id]);
  const found = useRows(target, { search: query || undefined, limit: 20 }, Boolean(target));
  const toggle = (id: string) =>
    onChange(selected.includes(id) ? selected.filter((item) => item !== id) : [...selected, id]);

  return (
    <div className="flex flex-col">
      <input
        autoFocus
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Search for a page…"
        aria-label="Search related pages"
        className="border-b bg-transparent p-2 text-sm outline-none"
      />
      <div className="max-h-64 overflow-y-auto p-1">
        {selected.length > 0 && <p className="px-2 py-1 text-xs text-muted-foreground">Linked</p>}
        {selected.map((id) => (
          <RelationChoice
            key={id}
            title={row.related?.[id] ?? ""}
            checked
            onClick={() => toggle(id)}
          />
        ))}
        <p className="px-2 py-1 text-xs text-muted-foreground">Link another page</p>
        {found.rows
          .filter((item) => !selected.includes(item.id))
          .map((item) => (
            <RelationChoice key={item.id} title={item.title} onClick={() => toggle(item.id)} />
          ))}
        {found.isError && (
          <p className="px-2 py-1 text-sm text-muted-foreground">
            The related database cannot be opened.
          </p>
        )}
      </div>
    </div>
  );
}

function RelationChoice({
  title,
  checked = false,
  onClick,
}: {
  title: string;
  checked?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "flex w-full items-center gap-2 rounded-sm px-2 py-1 text-left text-sm hover:bg-accent",
      )}
    >
      <FileText className="size-4 text-muted-foreground" />
      <span className="truncate">{title || "Untitled"}</span>
      {checked && <X className="ml-auto size-4 text-muted-foreground" />}
    </button>
  );
}
