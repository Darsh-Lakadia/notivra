"use client";

import { useQuery } from "@tanstack/react-query";
import {
  ArrowUpDown,
  Columns3,
  Eye,
  EyeOff,
  Filter,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { canSeeMembers, useWorkspace } from "@/features/workspaces";
import { listMembersOptions } from "@/lib/api/generated/@tanstack/react-query.gen";
import type { Condition, FilterGroupInput, Sort } from "@/lib/api/generated/types.gen";
import { cn } from "@/lib/utils";

import { useSchemaActions } from "../hooks/use-database-actions";
import {
  GROUPABLE,
  iconOf,
  needsValue,
  OPERATOR_LABELS,
  operatorsFor,
  type Property,
  valueKind,
} from "../utils/properties";
import {
  addCondition,
  isCondition,
  orderedEntries,
  setVisible,
  topFilter,
  type View,
  type ViewConfig,
} from "../utils/views";

import { PropertyDialog } from "./property-dialog";

interface ViewToolbarProps {
  databaseId: string;
  view: View;
  properties: Property[];
  editable: boolean;
  search: string;
  onSearch: (search: string) => void;
  onNew: () => void;
}

/** Filter, sort, group, properties and search, above the rows. */
export function ViewToolbar({
  databaseId,
  view,
  properties,
  editable,
  search,
  onSearch,
  onNew,
}: ViewToolbarProps) {
  const { changeView } = useSchemaActions(databaseId);
  const configure = (config: ViewConfig) => changeView.mutate({ id: view.id, config });
  const conditions = topFilter(view.config).conditions;
  const sorts = view.config.sorts ?? [];
  const [searching, setSearching] = useState(Boolean(search));

  return (
    <div className="flex items-center gap-0.5">
      {view.type === "board" && (
        <GroupMenu view={view} properties={properties} onChange={configure} />
      )}
      <FilterMenu view={view} properties={properties} onChange={configure}>
        <ToolbarButton active={conditions.length > 0} label="Filter" count={conditions.length}>
          <Filter />
        </ToolbarButton>
      </FilterMenu>
      <SortMenu view={view} properties={properties} onChange={configure}>
        <ToolbarButton active={sorts.length > 0} label="Sort" count={sorts.length}>
          <ArrowUpDown />
        </ToolbarButton>
      </SortMenu>
      {searching ? (
        <div className="flex items-center gap-1 rounded-md px-1">
          <Search className="size-4 text-muted-foreground" />
          <input
            autoFocus
            value={search}
            onChange={(event) => onSearch(event.target.value)}
            onBlur={() => !search && setSearching(false)}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                onSearch("");
                setSearching(false);
              }
            }}
            placeholder="Type to search…"
            aria-label="Search in this database"
            className="w-36 bg-transparent text-sm outline-none"
          />
        </div>
      ) : (
        <Button
          variant="ghost"
          size="icon-sm"
          className="text-muted-foreground"
          aria-label="Search"
          title="Search"
          onClick={() => setSearching(true)}
        >
          <Search />
        </Button>
      )}
      <PropertiesMenu
        databaseId={databaseId}
        view={view}
        properties={properties}
        editable={editable}
        onChange={configure}
      />
      {editable && (
        <Button size="sm" className="ml-1 h-7" onClick={onNew}>
          <Plus />
          New
        </Button>
      )}
    </div>
  );
}

function ToolbarButton({
  active,
  label,
  count,
  children,
  ...props
}: {
  active: boolean;
  label: string;
  count?: number;
  children: React.ReactNode;
} & React.ComponentProps<"button">) {
  return (
    <Button
      variant="ghost"
      size="sm"
      className={cn("h-7 px-2", active ? "text-primary" : "text-muted-foreground")}
      {...props}
    >
      {children}
      <span className={cn(!active && "sr-only sm:not-sr-only")}>{label}</span>
      {active && count ? <span className="sr-only">: {count}</span> : null}
    </Button>
  );
}

// --- Filter ---

function FilterMenu({
  view,
  properties,
  onChange,
  children,
}: {
  view: View;
  properties: Property[];
  onChange: (config: ViewConfig) => void;
  children: React.ReactElement;
}) {
  const filter = topFilter(view.config);
  const setFilter = (next: FilterGroupInput) =>
    onChange({ ...view.config, filter: next.conditions.length ? next : null });
  const setCondition = (index: number, condition: Condition) =>
    setFilter({
      ...filter,
      conditions: filter.conditions.map((item, at) => (at === index ? condition : item)),
    });

  return (
    <Popover>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent align="end" className="w-[min(34rem,95vw)] p-2">
        {filter.conditions.length === 0 && (
          <p className="px-1 py-2 text-sm text-muted-foreground">
            No filters. Only rows that match every filter are shown.
          </p>
        )}
        <ul className="flex flex-col gap-1.5">
          {filter.conditions.map((item, index) => (
            <li key={index} className="flex items-center gap-1.5">
              <span className="w-14 shrink-0 text-right text-sm text-muted-foreground">
                {index === 0 ? (
                  "Where"
                ) : index === 1 ? (
                  <button
                    type="button"
                    className="rounded px-1 hover:bg-accent"
                    onClick={() =>
                      setFilter({
                        ...filter,
                        combinator: filter.combinator === "or" ? "and" : "or",
                      })
                    }
                  >
                    {filter.combinator === "or" ? "Or" : "And"}
                  </button>
                ) : filter.combinator === "or" ? (
                  "Or"
                ) : (
                  "And"
                )}
              </span>
              {isCondition(item) ? (
                <ConditionEditor
                  condition={item}
                  properties={properties}
                  onChange={(condition) => setCondition(index, condition)}
                />
              ) : (
                <span className="flex-1 text-sm text-muted-foreground">
                  A group of {item.conditions.length} filters
                </span>
              )}
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="Remove filter"
                onClick={() =>
                  setFilter({
                    ...filter,
                    conditions: filter.conditions.filter((_, at) => at !== index),
                  })
                }
              >
                <X />
              </Button>
            </li>
          ))}
        </ul>
        <PropertyPicker
          properties={properties}
          label="Add a filter"
          onPick={(property) => onChange(addCondition(view.config, property))}
        />
      </PopoverContent>
    </Popover>
  );
}

function ConditionEditor({
  condition,
  properties,
  onChange,
}: {
  condition: Condition;
  properties: Property[];
  onChange: (condition: Condition) => void;
}) {
  const property = properties.find((item) => item.id === condition.property_id);
  if (!property)
    return <span className="flex-1 text-sm text-muted-foreground">Deleted property</span>;
  const operators =
    property.type === "relation" ? (["is_empty", "is_not_empty"] as const) : operatorsFor(property);

  return (
    <div className="flex min-w-0 flex-1 items-center gap-1.5">
      <Select
        value={property.id}
        onValueChange={(id) => {
          const next = properties.find((item) => item.id === id)!;
          onChange({ property_id: id, operator: operatorsFor(next)[0]! });
        }}
      >
        <SelectTrigger size="sm" className="w-32 shrink-0" aria-label="Property">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {properties.map((item) => (
            <SelectItem key={item.id} value={item.id}>
              {item.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select
        value={condition.operator}
        onValueChange={(operator) =>
          onChange({ ...condition, operator: operator as Condition["operator"] })
        }
      >
        <SelectTrigger size="sm" className="w-36 shrink-0" aria-label="Condition">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {operators.map((operator) => (
            <SelectItem key={operator} value={operator}>
              {OPERATOR_LABELS[operator]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {needsValue(condition.operator) && (
        <ConditionValue
          property={property}
          value={condition.value}
          onChange={(value) => onChange({ ...condition, value })}
        />
      )}
    </div>
  );
}

function ConditionValue({
  property,
  value,
  onChange,
}: {
  property: Property;
  value: unknown;
  onChange: (value: unknown) => void;
}) {
  const { id: workspaceId, role } = useWorkspace();
  const kind = valueKind(property);
  const members = useQuery({
    ...listMembersOptions({ path: { workspace_id: workspaceId }, query: { limit: 50 } }),
    enabled: kind === "person" && canSeeMembers(role),
  });
  const text = typeof value === "string" || typeof value === "number" ? String(value) : "";

  if (kind === "select" || kind === "multi_select") {
    return (
      <Select value={text} onValueChange={onChange}>
        <SelectTrigger size="sm" className="min-w-0 flex-1" aria-label="Value">
          <SelectValue placeholder="Option…" />
        </SelectTrigger>
        <SelectContent>
          {property.options.map((option) => (
            <SelectItem key={option.id} value={option.id}>
              {option.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    );
  }
  if (kind === "checkbox" || kind === "boolean") {
    return (
      <Select
        value={value === false ? "false" : "true"}
        onValueChange={(next) => onChange(next === "true")}
      >
        <SelectTrigger size="sm" className="min-w-0 flex-1" aria-label="Value">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="true">Checked</SelectItem>
          <SelectItem value="false">Unchecked</SelectItem>
        </SelectContent>
      </Select>
    );
  }
  if (kind === "person") {
    return (
      <Select value={text} onValueChange={onChange}>
        <SelectTrigger size="sm" className="min-w-0 flex-1" aria-label="Value">
          <SelectValue placeholder="Person…" />
        </SelectTrigger>
        <SelectContent>
          {members.data?.data.map(({ user }) => (
            <SelectItem key={user.id} value={user.id}>
              {user.display_name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    );
  }
  return (
    <Input
      aria-label="Value"
      type={kind === "number" ? "number" : kind === "date" ? "date" : "text"}
      value={text}
      placeholder="Value"
      onChange={(event) =>
        onChange(
          kind === "number"
            ? event.target.value === ""
              ? undefined
              : Number(event.target.value)
            : event.target.value,
        )
      }
      className="h-8 min-w-0 flex-1"
    />
  );
}

// --- Sort ---

function SortMenu({
  view,
  properties,
  onChange,
  children,
}: {
  view: View;
  properties: Property[];
  onChange: (config: ViewConfig) => void;
  children: React.ReactElement;
}) {
  const sorts = view.config.sorts ?? [];
  const setSorts = (next: Sort[]) => onChange({ ...view.config, sorts: next });
  const sortable = properties.filter((item) => item.type !== "relation");

  return (
    <Popover>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent align="end" className="w-[min(24rem,95vw)] p-2">
        {sorts.length === 0 && (
          <p className="px-1 py-2 text-sm text-muted-foreground">
            No sorts. Rows are in the order they were placed.
          </p>
        )}
        <ul className="flex flex-col gap-1.5">
          {sorts.map((sort, index) => (
            <li key={sort.property_id} className="flex items-center gap-1.5">
              <Select
                value={sort.property_id}
                onValueChange={(id) =>
                  setSorts(
                    sorts.map((item, at) => (at === index ? { ...item, property_id: id } : item)),
                  )
                }
              >
                <SelectTrigger size="sm" className="min-w-0 flex-1" aria-label="Sort by">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {sortable.map((item) => (
                    <SelectItem key={item.id} value={item.id}>
                      {item.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select
                value={sort.direction ?? "ascending"}
                onValueChange={(direction) =>
                  setSorts(
                    sorts.map((item, at) =>
                      at === index ? { ...item, direction: direction as Sort["direction"] } : item,
                    ),
                  )
                }
              >
                <SelectTrigger size="sm" className="w-32 shrink-0" aria-label="Direction">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="ascending">Ascending</SelectItem>
                  <SelectItem value="descending">Descending</SelectItem>
                </SelectContent>
              </Select>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label="Remove sort"
                onClick={() => setSorts(sorts.filter((_, at) => at !== index))}
              >
                <X />
              </Button>
            </li>
          ))}
        </ul>
        <PropertyPicker
          properties={sortable.filter(
            (item) => !sorts.some((sort) => sort.property_id === item.id),
          )}
          label="Add a sort"
          onPick={(property) =>
            setSorts([...sorts, { property_id: property.id, direction: "ascending" }])
          }
        />
      </PopoverContent>
    </Popover>
  );
}

function PropertyPicker({
  properties,
  label,
  onPick,
}: {
  properties: Property[];
  label: string;
  onPick: (property: Property) => void;
}) {
  if (properties.length === 0) return null;
  return (
    <Select value="" onValueChange={(id) => onPick(properties.find((item) => item.id === id)!)}>
      <SelectTrigger
        size="sm"
        className="mt-2 w-auto border-none text-muted-foreground shadow-none"
        aria-label={label}
      >
        <Plus />
        <span>{label}</span>
      </SelectTrigger>
      {/* Below the button. Lined up with the chosen item, nothing chosen could be off the screen. */}
      <SelectContent position="popper" align="start">
        {properties.map((item) => {
          const Icon = iconOf(item.type);
          return (
            <SelectItem key={item.id} value={item.id}>
              <Icon className="text-muted-foreground" />
              {item.name}
            </SelectItem>
          );
        })}
      </SelectContent>
    </Select>
  );
}

// --- Group and properties ---

function GroupMenu({
  view,
  properties,
  onChange,
}: {
  view: View;
  properties: Property[];
  onChange: (config: ViewConfig) => void;
}) {
  const groupable = properties.filter((item) => GROUPABLE.includes(item.type));
  return (
    <Select
      value={view.config.group_by ?? ""}
      onValueChange={(id) => onChange({ ...view.config, group_by: id })}
    >
      <SelectTrigger
        size="sm"
        className="h-7 w-auto border-none text-muted-foreground shadow-none"
        aria-label="Group by"
      >
        <Columns3 />
        <SelectValue placeholder="Group" />
      </SelectTrigger>
      <SelectContent>
        {groupable.map((item) => (
          <SelectItem key={item.id} value={item.id}>
            {item.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function PropertiesMenu({
  databaseId,
  view,
  properties,
  editable,
  onChange,
}: {
  databaseId: string;
  view: View;
  properties: Property[];
  editable: boolean;
  onChange: (config: ViewConfig) => void;
}) {
  const [adding, setAdding] = useState(false);
  const entries = orderedEntries(view, properties);
  return (
    <>
      <Popover>
        <PopoverTrigger asChild>
          <Button
            variant="ghost"
            size="icon-sm"
            className="text-muted-foreground"
            aria-label="Properties"
            title="Properties"
          >
            <SlidersHorizontal />
          </Button>
        </PopoverTrigger>
        <PopoverContent align="end" className="w-64 p-1">
          <p className="px-2 py-1 text-xs text-muted-foreground">Shown in this view</p>
          {entries.map(({ entry, property }) => {
            const Icon = iconOf(property.type);
            const visible = entry.visible !== false;
            return (
              <div
                key={property.id}
                className="flex items-center gap-2 rounded-sm px-2 py-1 text-sm"
              >
                <Icon className="size-4 text-muted-foreground" />
                <span className="flex-1 truncate">{property.name}</span>
                {property.type !== "title" && (
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`${visible ? "Hide" : "Show"} ${property.name}`}
                    onClick={() => onChange(setVisible(view, properties, property.id, !visible))}
                  >
                    {visible ? <Eye /> : <EyeOff className="text-muted-foreground" />}
                  </Button>
                )}
              </div>
            );
          })}
          {editable && (
            <Button
              variant="ghost"
              size="sm"
              className="mt-1 w-full justify-start text-muted-foreground"
              onClick={() => setAdding(true)}
            >
              <Plus />
              New property
            </Button>
          )}
        </PopoverContent>
      </Popover>
      <PropertyDialog
        databaseId={databaseId}
        properties={properties}
        open={adding}
        onOpenChange={setAdding}
      />
    </>
  );
}
