# ADR-0006: Page hierarchy with adjacency list, ltree path and fractional index

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
Nesting depth is unlimited. We need fast sidebar loads, breadcrumbs, subtree operations (trash, export, permission inheritance), cheap reordering, and no recursive queries on hot paths.

## Decision
- **`pages.parent_id`** for children lookups.
- **`pages.path ltree`**, a materialized ancestor path with a GiST index, for breadcrumbs, subtrees and permission inheritance.
- **`pages.position text COLLATE "C"`**, a fractional index, so a reorder writes one row.
- A move updates the subtree paths in one statement.

## Alternatives considered
- **Recursive CTEs only.** Rejected for hot paths, as the brief requires.
- **Closure table.** A move costs subtree size × depth writes, and the table grows large.
- **Nested sets.** Every insert or move rewrites a big part of the table.

## Consequences
- Ties us to PostgreSQL's `ltree` extension, which is acceptable because PostgreSQL is the chosen database.
- Moving a very large subtree is O(subtree), but it is one statement.
