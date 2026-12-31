"use client";

import { useQuery } from "@tanstack/react-query";
import { GripVertical, Plus, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useWorkspace } from "@/features/workspaces";
import { searchPagesOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { OptionInput } from "@/lib/api/generated/types.gen";
import { errorMessage } from "@/lib/api/problem";

import { useSchemaActions } from "../hooks/use-database-actions";
import { useDatabase } from "../queries";
import {
  labelOf,
  nextColor,
  OPTION_COLORS,
  type OptionColor,
  PROPERTY_TYPES,
  type Property,
  type PropertyType,
} from "../utils/properties";

import { OptionTag } from "./cell-value";

const NUMBER_FORMATS = [
  ["number", "Number"],
  ["number_with_commas", "Number with commas"],
  ["percent", "Percent"],
  ["dollar", "US dollar"],
  ["euro", "Euro"],
  ["pound", "Pound"],
  ["yen", "Yen"],
  ["rupee", "Rupee"],
] as const;

const DATE_FORMATS = [
  ["long", "Full date"],
  ["short", "Short date"],
  ["relative", "Relative"],
  ["iso", "Year-month-day"],
] as const;

export const ROLLUP_FUNCTIONS = [
  ["show_original", "Show original"],
  ["count_all", "Count all"],
  ["count_values", "Count values"],
  ["count_unique", "Count unique values"],
  ["count_empty", "Count empty"],
  ["count_not_empty", "Count not empty"],
  ["percent_empty", "Percent empty"],
  ["percent_not_empty", "Percent not empty"],
  ["sum", "Sum"],
  ["average", "Average"],
  ["median", "Median"],
  ["min", "Min"],
  ["max", "Max"],
  ["range", "Range"],
  ["earliest_date", "Earliest date"],
  ["latest_date", "Latest date"],
  ["date_range", "Date range"],
  ["checked", "Checked"],
  ["unchecked", "Unchecked"],
  ["percent_checked", "Percent checked"],
  ["percent_unchecked", "Percent unchecked"],
] as const;

const COLOR_NAMES: Record<OptionColor, string> = {
  default: "Default",
  gray: "Gray",
  brown: "Brown",
  orange: "Orange",
  yellow: "Yellow",
  green: "Green",
  blue: "Blue",
  purple: "Purple",
  pink: "Pink",
  red: "Red",
};

interface PropertyDialogProps {
  databaseId: string;
  properties: Property[];
  /** Left out to add a property. */
  property?: Property;
  /** The type a new property starts with. */
  type?: PropertyType;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

type Config = Record<string, unknown>;

const str = (value: unknown) => (typeof value === "string" ? value : "");

/** A name that is not taken yet: Status, Status 2, Status 3. */
export function freeName(base: string, properties: Property[]): string {
  const taken = new Set(properties.map((item) => item.name.toLowerCase()));
  if (!taken.has(base.toLowerCase())) return base;
  let number = 2;
  while (taken.has(`${base} ${number}`.toLowerCase())) number += 1;
  return `${base} ${number}`;
}

export function PropertyDialog(props: PropertyDialogProps) {
  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      <DialogContent className="sm:max-w-md">
        {props.open && <PropertyForm {...props} />}
      </DialogContent>
    </Dialog>
  );
}

function PropertyForm({
  databaseId,
  properties,
  property,
  type: startType = "text",
  onOpenChange,
}: PropertyDialogProps) {
  const { addProperty, changeProperty } = useSchemaActions(databaseId);
  const [name, setName] = useState(property?.name ?? freeName(labelOf(startType), properties));
  const [type, setType] = useState<PropertyType>(property?.type ?? startType);
  const [config, setConfig] = useState<Config>(property?.config ?? {});
  const [options, setOptions] = useState<OptionInput[]>(
    property?.options.map(({ id, name: optionName, color }) => ({ id, name: optionName, color })) ??
      [],
  );
  const [twoWay, setTwoWay] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pending = addProperty.isPending || changeProperty.isPending;
  const typeChanged = property !== undefined && property.type !== type;
  const isTitle = property?.type === "title";

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    const hasOptions = type === "select" || type === "multi_select";
    const body = {
      name: name.trim(),
      config: configFor(type, config),
      ...(hasOptions ? { options: options.filter((option) => option.name.trim()) } : {}),
    };
    const done = {
      onSuccess: () => onOpenChange(false),
      onError: (cause: unknown) => setError(errorMessage(cause)),
    };
    if (property) {
      changeProperty.mutate(
        {
          id: property.id,
          ...body,
          ...(typeChanged ? { type } : {}),
          // When the type changes, the API makes the options from the values.
          ...(typeChanged &&
          hasOptions &&
          property.type !== "select" &&
          property.type !== "multi_select"
            ? { options: undefined }
            : {}),
        },
        done,
      );
    } else {
      addProperty.mutate(
        {
          ...body,
          type,
          paired_name: type === "relation" && twoWay ? freeName("Related", []) : null,
        },
        done,
      );
    }
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{property ? "Edit property" : "New property"}</DialogTitle>
        <DialogDescription>
          {property
            ? "Changing the type converts the values that fit."
            : "A new column for every row."}
        </DialogDescription>
      </DialogHeader>
      <div className="grid gap-1.5">
        <Label htmlFor="property-name">Name</Label>
        <Input
          id="property-name"
          autoFocus
          required
          maxLength={200}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </div>
      {!isTitle && (
        <div className="grid gap-1.5">
          <Label>Type</Label>
          <Select
            value={type}
            onValueChange={(value) => {
              setType(value as PropertyType);
              setConfig({});
            }}
          >
            <SelectTrigger aria-label="Type">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {PROPERTY_TYPES.map(({ type: item, label, Icon }) => (
                <SelectItem key={item} value={item}>
                  <Icon className="text-muted-foreground" />
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      )}
      {type === "number" && (
        <Choice
          label="Number format"
          value={str(config.format) || "number"}
          choices={NUMBER_FORMATS}
          onChange={(format) => setConfig({ ...config, format })}
        />
      )}
      {type === "date" && (
        <Choice
          label="Date format"
          value={str(config.format) || "long"}
          choices={DATE_FORMATS}
          onChange={(format) => setConfig({ ...config, format })}
        />
      )}
      {(type === "select" || type === "multi_select") && (
        <OptionsEditor options={options} onChange={setOptions} />
      )}
      {type === "relation" && (
        <RelationFields
          databaseId={databaseId}
          value={str(config.database_id)}
          onChange={(target) => setConfig({ database_id: target })}
          twoWay={twoWay}
          onTwoWayChange={property ? undefined : setTwoWay}
        />
      )}
      {type === "rollup" && (
        <RollupFields properties={properties} config={config} onChange={setConfig} />
      )}
      {type === "formula" && (
        <div className="grid gap-1.5">
          <Label htmlFor="formula">Formula</Label>
          <textarea
            id="formula"
            required
            rows={4}
            maxLength={2000}
            spellCheck={false}
            value={str(config.expression)}
            onChange={(event) => setConfig({ expression: event.target.value })}
            placeholder={'prop("Price") * prop("Quantity")'}
            className="rounded-md border bg-transparent px-3 py-2 font-mono text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
          <p className="text-xs text-muted-foreground">
            Use prop(&quot;Name&quot;) for a property, and functions such as if, concat, round,
            dateBetween and formatDate.
          </p>
          {property?.problem && <p className="text-sm text-destructive">{property.problem}</p>}
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <DialogFooter>
        <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
          Cancel
        </Button>
        <Button type="submit" disabled={pending}>
          {property ? "Save" : "Add property"}
        </Button>
      </DialogFooter>
    </form>
  );
}

/** Only the settings that the type has. */
function configFor(type: PropertyType, config: Config): Config {
  switch (type) {
    case "number":
      return {
        format: str(config.format) || "number",
        ...(typeof config.decimals === "number" ? { decimals: config.decimals } : {}),
      };
    case "date":
      return { format: str(config.format) || "long" };
    case "relation":
      return {
        database_id: config.database_id,
        ...(config.paired_property_id ? { paired_property_id: config.paired_property_id } : {}),
      };
    case "rollup":
      return {
        relation_property_id: config.relation_property_id,
        target_property_id: config.target_property_id,
        function: str(config.function) || "show_original",
      };
    case "formula":
      return { expression: str(config.expression) };
    case "title":
    case "text":
    case "select":
    case "multi_select":
    case "checkbox":
    case "url":
    case "email":
    case "person":
      return {};
  }
}

function Choice({
  label,
  value,
  choices,
  onChange,
}: {
  label: string;
  value: string;
  choices: readonly (readonly [string, string])[];
  onChange: (value: string) => void;
}) {
  return (
    <div className="grid gap-1.5">
      <Label>{label}</Label>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger aria-label={label}>
          <SelectValue placeholder="Choose…" />
        </SelectTrigger>
        <SelectContent>
          {choices.map(([id, text]) => (
            <SelectItem key={id} value={id}>
              {text}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function OptionsEditor({
  options,
  onChange,
}: {
  options: OptionInput[];
  onChange: (options: OptionInput[]) => void;
}) {
  const set = (index: number, change: Partial<OptionInput>) =>
    onChange(options.map((option, at) => (at === index ? { ...option, ...change } : option)));
  return (
    <div className="grid gap-1.5">
      <Label>Options</Label>
      <ul className="flex max-h-56 flex-col gap-1 overflow-y-auto">
        {options.map((option, index) => (
          <li key={option.id ?? index} className="flex items-center gap-1.5">
            <GripVertical className="size-4 shrink-0 text-muted-foreground/50" aria-hidden />
            <Input
              aria-label="Option name"
              maxLength={100}
              value={option.name}
              onChange={(event) => set(index, { name: event.target.value })}
              className="h-8"
            />
            <Select
              value={option.color ?? "default"}
              onValueChange={(color) => set(index, { color: color as OptionColor })}
            >
              <SelectTrigger aria-label="Option color" className="h-8 w-28 shrink-0">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {OPTION_COLORS.map((color) => (
                  <SelectItem key={color} value={color}>
                    <OptionTag name={COLOR_NAMES[color]} color={color} />
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label={`Delete ${option.name || "option"}`}
              onClick={() => onChange(options.filter((_, at) => at !== index))}
            >
              <Trash2 />
            </Button>
          </li>
        ))}
      </ul>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        className="justify-start text-muted-foreground"
        onClick={() =>
          onChange([
            ...options,
            { name: "", color: nextColor(options as { color: OptionColor }[]) },
          ])
        }
      >
        <Plus />
        Add an option
      </Button>
    </div>
  );
}

function RelationFields({
  databaseId,
  value,
  onChange,
  twoWay,
  onTwoWayChange,
}: {
  databaseId: string;
  value: string;
  onChange: (databaseId: string) => void;
  twoWay: boolean;
  onTwoWayChange?: (twoWay: boolean) => void;
}) {
  const { id: workspaceId } = useWorkspace();
  const [query, setQuery] = useState("");
  const found = useQuery(
    searchPagesOptions({ path: { workspace_id: workspaceId }, query: { q: query || undefined } }),
  );
  const databases = (found.data ?? []).filter((page) => page.kind === "database");
  const chosen = useDatabase(value || databaseId);

  return (
    <div className="grid gap-1.5">
      <Label htmlFor="relation-search">Related database</Label>
      <Input
        id="relation-search"
        placeholder="Search databases…"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
      <div className="flex max-h-40 flex-col overflow-y-auto rounded-md border p-1">
        {databases.map((page) => (
          <button
            key={page.id}
            type="button"
            onClick={() => onChange(page.id)}
            aria-pressed={page.id === value}
            className="rounded-sm px-2 py-1 text-left text-sm hover:bg-accent aria-pressed:bg-accent aria-pressed:font-medium"
          >
            {page.icon ? `${page.icon} ` : ""}
            {page.title || "Untitled"}
            {page.id === databaseId && (
              <span className="text-muted-foreground"> (this database)</span>
            )}
          </button>
        ))}
        {databases.length === 0 && (
          <p className="px-2 py-1 text-sm text-muted-foreground">No databases found</p>
        )}
      </div>
      {value && chosen.isError && (
        <p className="text-sm text-destructive">You cannot open that database.</p>
      )}
      {onTwoWayChange && value && value !== databaseId && (
        <label className="mt-1 flex items-center justify-between text-sm">
          Show on the related database too
          <Switch checked={twoWay} onCheckedChange={onTwoWayChange} />
        </label>
      )}
    </div>
  );
}

function RollupFields({
  properties,
  config,
  onChange,
}: {
  properties: Property[];
  config: Config;
  onChange: (config: Config) => void;
}) {
  const relations = properties.filter((item) => item.type === "relation");
  const relation = relations.find((item) => item.id === config.relation_property_id);
  const target = str(relation?.config.database_id);
  const related = useDatabase(target || "none");
  const targets = target ? (related.data?.properties ?? []) : [];

  if (relations.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        A rollup summarizes the pages of a relation. Add a relation property first.
      </p>
    );
  }
  return (
    <>
      <Choice
        label="Relation"
        value={str(config.relation_property_id)}
        choices={relations.map((item) => [item.id, item.name] as const)}
        onChange={(id) =>
          onChange({ ...config, relation_property_id: id, target_property_id: undefined })
        }
      />
      {relation && (
        <Choice
          label="Property"
          value={str(config.target_property_id)}
          choices={targets.map((item) => [item.id, item.name] as const)}
          onChange={(id) => onChange({ ...config, target_property_id: id })}
        />
      )}
      <Choice
        label="Calculate"
        value={str(config.function) || "show_original"}
        choices={ROLLUP_FUNCTIONS}
        onChange={(fn) => onChange({ ...config, function: fn })}
      />
    </>
  );
}
