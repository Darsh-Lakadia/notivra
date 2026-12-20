# ADR-0006: Page hierarchy with adjacency list, materialized path and fractional index

- **Status:** Accepted, amended 2026-12-20
- **Date:** 2026-12-16

## Context
Nesting depth is unlimited. We need fast sidebar loads, breadcrumbs, subtree operations (trash, export, permission inheritance), cheap reordering, and no recursive queries on hot paths.

## Decision
- **`pages.parent_id`** for children lookups.
- **`pages.path uuid[]`**, a materialized ancestor path (from the top, including the page) with a GIN index, for breadcrumbs, subtrees and permission inheritance.
- **`pages.position text COLLATE "C"`**, a fractional index, so a reorder writes one row.
- A move updates the subtree paths in one statement.

## Alternatives considered
- **Recursive CTEs only.** Rejected for hot paths, as the brief requires.
- **Closure table.** A move costs subtree size × depth writes, and the table grows large.
- **Nested sets.** Every insert or move rewrites a big part of the table.

## Consequences
- Ties us to PostgreSQL's arrays and GIN indexes, which is acceptable because PostgreSQL is the chosen database.
- Moving a very large subtree is O(subtree), but it is one statement.

## Amendment, 2026-12-20: `uuid[]` instead of `ltree`
The path was planned as `ltree` with a GiST index. A test before building on it showed that PostgreSQL cannot insert a page below about 50 levels that way ("stack depth limit exceeded"), because each label is a 32-character ID and index entries grow with the depth. The requirement is 1,000 levels.

The same loop with `uuid[]` and a GIN index inserted all 1,000 levels. The pattern stays the same, a materialized path that one statement updates, and only the column type and the operators change:

| Need | Query |
|---|---|
| Page and everything below it | `path @> ARRAY[page_id]` |
| Everything above it | `id = ANY(path)` |

Array elements are the IDs themselves, so nothing has to be converted. The extension was removed.

Positions are calculated on the server only. The browser sends "after this page", so the algorithm exists once.
