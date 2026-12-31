import {
  AtSign,
  Calendar,
  CheckSquare,
  ChevronDownCircle,
  Hash,
  Link,
  List,
  type LucideIcon,
  Sigma,
  Text,
  Type,
  User,
  ArrowUpRight,
  Search,
} from "lucide-react";

import type {
  Condition,
  OptionResponse,
  PropertyResponse,
  RowResponse,
} from "@/lib/api/generated/types.gen";

export type Property = PropertyResponse;
export type PropertyType = Property["type"];
export type Row = RowResponse;
export type Operator = Condition["operator"];
export type OptionColor = OptionResponse["color"];

export interface DateValue {
  start: string;
  end?: string | null;
  has_time?: boolean;
}

export const PROPERTY_TYPES: { type: PropertyType; label: string; Icon: LucideIcon }[] = [
  { type: "text", label: "Text", Icon: Text },
  { type: "number", label: "Number", Icon: Hash },
  { type: "select", label: "Select", Icon: ChevronDownCircle },
  { type: "multi_select", label: "Multi-select", Icon: List },
  { type: "date", label: "Date", Icon: Calendar },
  { type: "person", label: "Person", Icon: User },
  { type: "checkbox", label: "Checkbox", Icon: CheckSquare },
  { type: "url", label: "URL", Icon: Link },
  { type: "email", label: "Email", Icon: AtSign },
  { type: "relation", label: "Relation", Icon: ArrowUpRight },
  { type: "rollup", label: "Rollup", Icon: Search },
  { type: "formula", label: "Formula", Icon: Sigma },
];

export const iconOf = (type: PropertyType): LucideIcon =>
  type === "title" ? Type : (PROPERTY_TYPES.find((item) => item.type === type)?.Icon ?? Text);

export const labelOf = (type: PropertyType): string =>
  type === "title" ? "Title" : (PROPERTY_TYPES.find((item) => item.type === type)?.label ?? type);

export const COMPUTED: PropertyType[] = ["rollup", "formula"];
export const isComputed = (property: Property) => COMPUTED.includes(property.type);
export const isEditableType = (property: Property) => !isComputed(property);

/** What the value is, for a formula or a rollup the type of its result. */
export function valueKind(property: Property): PropertyType | "boolean" | "list" {
  if (!isComputed(property)) return property.type;
  if (property.config.function === "show_original") return "list";
  return property.result_type === "boolean" ? "boolean" : (property.result_type ?? "text");
}

export const OPTION_COLORS: OptionColor[] = [
  "default",
  "gray",
  "brown",
  "orange",
  "yellow",
  "green",
  "blue",
  "purple",
  "pink",
  "red",
];

/** A new option gets the next color, as in a box of crayons used in order. */
export const nextColor = (options: { color: OptionColor }[]): OptionColor =>
  OPTION_COLORS[(options.length % (OPTION_COLORS.length - 1)) + 1]!;

export const GROUPABLE: PropertyType[] = ["select", "person", "checkbox"];

// --- Filters ---

const TEXT_OPERATORS: Operator[] = [
  "contains",
  "not_contains",
  "equals",
  "not_equals",
  "starts_with",
  "ends_with",
  "is_empty",
  "is_not_empty",
];
const NUMBER_OPERATORS: Operator[] = [
  "equals",
  "not_equals",
  "greater_than",
  "less_than",
  "greater_than_or_equal",
  "less_than_or_equal",
  "is_empty",
  "is_not_empty",
];
const DATE_OPERATORS: Operator[] = [
  "equals",
  "before",
  "after",
  "on_or_before",
  "on_or_after",
  "is_empty",
  "is_not_empty",
];
const CHOICE_OPERATORS: Operator[] = ["equals", "not_equals", "is_empty", "is_not_empty"];
const ITEM_OPERATORS: Operator[] = ["contains", "not_contains", "is_empty", "is_not_empty"];

export function operatorsFor(property: Property): Operator[] {
  switch (valueKind(property)) {
    case "number":
      return NUMBER_OPERATORS;
    case "date":
      return DATE_OPERATORS;
    case "checkbox":
    case "boolean":
      return ["equals"];
    case "select":
      return CHOICE_OPERATORS;
    case "multi_select":
    case "person":
    case "relation":
      return ITEM_OPERATORS;
    case "title":
    case "text":
    case "url":
    case "email":
    case "formula":
    case "rollup":
    case "list":
      return TEXT_OPERATORS;
  }
}

export const OPERATOR_LABELS: Record<Operator, string> = {
  equals: "Is",
  not_equals: "Is not",
  contains: "Contains",
  not_contains: "Does not contain",
  starts_with: "Starts with",
  ends_with: "Ends with",
  greater_than: ">",
  greater_than_or_equal: "≥",
  less_than: "<",
  less_than_or_equal: "≤",
  before: "Is before",
  after: "Is after",
  on_or_before: "Is on or before",
  on_or_after: "Is on or after",
  is_empty: "Is empty",
  is_not_empty: "Is not empty",
};

export const needsValue = (operator: Operator) =>
  operator !== "is_empty" && operator !== "is_not_empty";

// --- Display ---

const CURRENCIES: Record<string, string> = {
  dollar: "USD",
  euro: "EUR",
  pound: "GBP",
  yen: "JPY",
  rupee: "INR",
};

export function formatNumber(value: number, config: Property["config"]): string {
  const format = typeof config.format === "string" ? config.format : "number";
  const decimals = typeof config.decimals === "number" ? config.decimals : undefined;
  const digits = { minimumFractionDigits: decimals, maximumFractionDigits: decimals ?? 8 };
  if (format === "percent") {
    return new Intl.NumberFormat(undefined, { style: "percent", ...digits }).format(value / 100);
  }
  if (format in CURRENCIES) {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: CURRENCIES[format],
      ...(decimals === undefined ? {} : digits),
    }).format(value);
  }
  return new Intl.NumberFormat(undefined, {
    useGrouping: format === "number_with_commas",
    ...digits,
  }).format(value);
}

/** A day without a time is kept as that day everywhere, not moved by time zones. */
export const toDate = (value: string) =>
  value.length === 10 ? new Date(`${value}T00:00:00`) : new Date(value);

export function formatDate(value: DateValue, config: Property["config"] = {}): string {
  const format = typeof config.format === "string" ? config.format : "long";
  const one = (moment: string) => {
    const date = toDate(moment);
    if (format === "iso") return value.has_time ? date.toISOString().slice(0, 16) : moment;
    if (format === "relative") return relativeDay(date);
    return date.toLocaleString(undefined, {
      dateStyle: format === "short" ? "short" : "medium",
      ...(value.has_time ? { timeStyle: "short" } : {}),
    });
  };
  return value.end ? `${one(value.start)} → ${one(value.end)}` : one(value.start);
}

function relativeDay(date: Date): string {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const day = new Date(date);
  day.setHours(0, 0, 0, 0);
  const days = Math.round((day.getTime() - today.getTime()) / 86_400_000);
  return new Intl.RelativeTimeFormat(undefined, { numeric: "auto" }).format(days, "day");
}

export const isDateValue = (value: unknown): value is DateValue =>
  typeof value === "object" && value !== null && typeof (value as DateValue).start === "string";

/** A day as the API takes it: 2026-01-31. */
export const dayString = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

export const idsOf = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];

export const titleProperty = (properties: Property[]) =>
  properties.find((item) => item.type === "title");
