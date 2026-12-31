import type {
  Condition,
  FilterGroupInput,
  QueryRequest,
  Sort,
  ViewConfigInput,
  ViewProperty,
  ViewResponse,
} from "@/lib/api/generated/types.gen";

import { operatorsFor, type Property } from "./properties";

export type View = ViewResponse;
export type ViewType = View["type"];
export type ViewConfig = ViewConfigInput;

export const DEFAULT_WIDTH = 200;
export const TITLE_WIDTH = 280;
export const MIN_WIDTH = 80;

export const isCondition = (item: Condition | FilterGroupInput): item is Condition =>
  "property_id" in item;

/** The properties a view shows, in its order. Properties it does not know yet come last. */
export function visibleProperties(view: View, properties: Property[]): Property[] {
  return orderedEntries(view, properties)
    .filter(({ entry }) => entry.visible !== false)
    .map(({ property }) => property);
}

export function orderedEntries(view: View, properties: Property[]) {
  const listed = view.config.properties ?? [];
  const byId = new Map(properties.map((property) => [property.id, property]));
  const known = listed
    .filter((entry) => byId.has(entry.id))
    .map((entry) => ({ entry, property: byId.get(entry.id)! }));
  const seen = new Set(known.map(({ property }) => property.id));
  // In a new table everything shows. Elsewhere only the title, until people choose more.
  const others = properties
    .filter((property) => !seen.has(property.id))
    .map((property) => ({
      entry: {
        id: property.id,
        visible: view.type === "table" || property.type === "title",
      } as ViewProperty,
      property,
    }));
  const all = [...known, ...others];
  // The title comes first in every view.
  return [
    ...all.filter(({ property }) => property.type === "title"),
    ...all.filter(({ property }) => property.type !== "title"),
  ];
}

const entriesOf = (config: ViewConfig, properties: Property[], view?: View) =>
  orderedEntries(view ?? ({ type: "table", config } as View), properties).map(({ entry }) => entry);

export function setVisible(
  view: View,
  properties: Property[],
  propertyId: string,
  visible: boolean,
): ViewConfig {
  return {
    ...view.config,
    properties: entriesOf(view.config, properties, view).map((entry) =>
      entry.id === propertyId ? { ...entry, visible } : entry,
    ),
  };
}

export const hideProperty = (config: ViewConfig, properties: Property[], propertyId: string) =>
  ({
    ...config,
    properties: entriesOf(config, properties).map((entry) =>
      entry.id === propertyId ? { ...entry, visible: false } : entry,
    ),
  }) satisfies ViewConfig;

export function setWidth(view: View, properties: Property[], propertyId: string, width: number) {
  return {
    ...view.config,
    properties: entriesOf(view.config, properties, view).map((entry) =>
      entry.id === propertyId ? { ...entry, width: Math.round(width) } : entry,
    ),
  } satisfies ViewConfig;
}

/** Moves a property to just before another, in this view only. */
export function moveProperty(
  view: View,
  properties: Property[],
  id: string,
  beforeId: string | null,
) {
  const entries = entriesOf(view.config, properties, view);
  const moving = entries.find((entry) => entry.id === id);
  if (!moving) return view.config;
  const rest = entries.filter((entry) => entry.id !== id);
  const at = beforeId ? rest.findIndex((entry) => entry.id === beforeId) : rest.length;
  rest.splice(at < 0 ? rest.length : at, 0, moving);
  return { ...view.config, properties: rest } satisfies ViewConfig;
}

export function widthOf(view: View, property: Property): number {
  const entry = view.config.properties?.find((item) => item.id === property.id);
  return entry?.width ?? (property.type === "title" ? TITLE_WIDTH : DEFAULT_WIDTH);
}

export function setSort(
  config: ViewConfig,
  propertyId: string,
  direction: Sort["direction"],
): ViewConfig {
  const others = (config.sorts ?? []).filter((sort) => sort.property_id !== propertyId);
  return { ...config, sorts: [{ property_id: propertyId, direction }, ...others].slice(0, 10) };
}

export function topFilter(config: ViewConfig): FilterGroupInput {
  return config.filter ?? { combinator: "and", conditions: [] };
}

export function addCondition(config: ViewConfig, property: Property): ViewConfig {
  const filter = topFilter(config);
  const operator = operatorsFor(property)[0]!;
  const value = property.type === "checkbox" ? true : undefined;
  return {
    ...config,
    filter: {
      ...filter,
      conditions: [...filter.conditions, { property_id: property.id, operator, value }],
    },
  };
}

/** A condition that has no value yet changes nothing, so the API does not get it. */
function complete(filter: FilterGroupInput): FilterGroupInput | null {
  const conditions = filter.conditions
    .map((item) => (isCondition(item) ? item : complete(item)))
    .filter((item): item is Condition | FilterGroupInput => {
      if (item === null) return false;
      if (!isCondition(item)) return true;
      if (item.operator === "is_empty" || item.operator === "is_not_empty") return true;
      return item.value !== undefined && item.value !== null && item.value !== "";
    });
  return conditions.length ? { ...filter, conditions } : null;
}

export function toQuery(
  view: View,
  search: string,
  extra: Partial<QueryRequest> = {},
): QueryRequest {
  const filter = view.config.filter ? complete(view.config.filter) : null;
  return {
    filter,
    sorts: view.config.sorts ?? [],
    search: search.trim() || null,
    limit: 50,
    ...extra,
  };
}

/** Adds a condition to the view's own filter, for example the dates a calendar shows. */
export function withConditions(query: QueryRequest, conditions: Condition[]): QueryRequest {
  if (conditions.length === 0) return query;
  return {
    ...query,
    filter: {
      combinator: "and",
      conditions: query.filter ? [query.filter, ...conditions] : conditions,
    },
  };
}

export const VIEW_LABELS: Record<ViewType, string> = {
  table: "Table",
  board: "Board",
  list: "List",
  gallery: "Gallery",
  calendar: "Calendar",
};
