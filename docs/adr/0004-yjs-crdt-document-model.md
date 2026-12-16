# ADR-0004: Yjs CRDT as the source of truth for documents

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
- Pages can be very long.
- Edits must survive network failures.
- Multiple devices and users edit concurrently.
- Content must never be silently overwritten.

## Decision
- Page content is a Yjs `Y.Doc` (`Y.XmlFragment "default"`, `Y.Text "title"`), bound to TipTap through the Collaboration extension and persisted on the client with y-indexeddb.
- **Server storage:**
  - an append-only `document_updates` table;
  - a compacted `documents.state`;
  - derived data computed by workers: a ProseMirror JSON snapshot, search chunks and reference rows;
  - full-state snapshots in `page_revisions`.
- Converting Yjs XML to ProseMirror JSON is **generic** (node type, attributes, marks), so Python never duplicates the editor schema for reading.

## Alternatives considered
- **ProseMirror JSON in one JSONB column.** Every save rewrites the whole document, and concurrent saves overwrite each other.
- **One database row per block.** Doesn't match TipTap's single-document model and still needs its own merge logic.
- **OT (operational transform).** Needs a central sequencer, and offline support is harder.

## Consequences
- Saves are incremental, offline edits merge, and real-time co-editing comes from the same mechanism.
- Server-side reads use the derived data instead of the live document.
- A compaction job and derivation workers are needed.
- History uses explicit snapshots, not Yjs's delete set.
