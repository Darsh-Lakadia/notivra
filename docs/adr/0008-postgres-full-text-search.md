# ADR-0008: PostgreSQL full-text search first

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
Global, workspace-wide, title and full-text search with suggestions, filtered by permissions. The brief asks to evaluate PostgreSQL FTS before adding external infrastructure.

## Decision
- A `search_chunks` table: page text split into chunks of about 2,000 words, because a `tsvector` is limited to 1 MB.
- A stored generated `tsvector` using the `simple` configuration plus `unaccent`, with a GIN index.
- A trigram GIN index on `(workspace_id, title)` for suggestions.
- `ts_headline` only for the top N results.
- Permissions are filtered in SQL.
- A `SearchPort` interface leaves room to swap engines later.

## Alternatives considered
- **Meilisearch, Typesense or OpenSearch now.** Extra infrastructure and permission sync, which isn't needed at this scale.
- **Language-specific text configurations.** Better stemming, but wrong for mixed-language workspaces. Could become a per-workspace setting later.

## Consequences
- No extra service, and search is transactionally consistent with the data.
- Ranking is simpler than a dedicated engine's.
- We revisit only if NFR-PERF-05 is not met.
