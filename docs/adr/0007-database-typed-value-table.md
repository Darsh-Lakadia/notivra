# ADR-0007: Typed value table for database properties

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
Databases (the Notion feature) need dynamic, user-defined properties with server-side filtering, sorting, grouping and pagination over large row counts. The brief says not to put everything in one JSON column without weighing the consequences.

## Decision
- Rows are pages (`kind='database_row'`).
- Values go in `row_values` with **typed columns** (`value_text`, `value_number`, `value_date_*`, `value_bool`, `value_option_id`) and **partial per-type indexes** on `(property_id, value, row_id)`.
- Multi-select, person and relation values use join tables.
- View configuration is JSONB, validated by Pydantic.
- **Formulas and rollups:**
  - evaluated in Python only, with a safe parser and no `eval`;
  - results stored in `row_values` and recomputed by workers when dependencies change.

## Alternatives considered
- **JSONB per row with a GIN index.** It can't do per-property range or sort indexes, the planner's estimates are poor, and partial updates are awkward.
- **Real tables per database (dynamic DDL).** Migrations, permissions and a schema per user make it fragile.
- **Evaluating formulas on the client.** It duplicates logic and can't drive server-side sort and filter.

## Consequences
- Every filter and sort can use an index, and keyset pagination works.
- Writes touch more rows than a JSONB approach would.
- A query compiler module is needed, and it is unit-tested heavily.

## Amendment (Phase 7, 2026-12-31)

The three tables for multi-valued properties (`row_value_options`, `row_value_people`, `row_relations`) were built as one table, `row_value_items (row_id, property_id, item_id, database_id, position)`. The item is an option, a user or a row, which the property's type tells. They had the same shape and the same queries; one table gives one code path for filters, groups, copies and reverse lookups. The cost is that `item_id` has no foreign key, so the service removes items when options or rows are deleted. Single values stay in `row_values` as decided.
