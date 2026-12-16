# ADR-0010: Authorization with workspace RBAC and an inherited page ACL

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
Workspaces have roles. Pages can be shared individually, permissions inherit down the tree with overrides, and guests see only what's shared with them. Every check is enforced on the server.

## Decision
- **Roles:** Owner, Admin, Member, Guest.
- **Page access levels:** `full_access > can_edit > can_comment > can_view > none`. Pages inherit until a **boundary** (`inherit_permissions=false`).
- **Effective access:** `max(workspace default at the root, grants from the boundary down to the page)`. Owners and admins always have full access.
- **Evaluation:** a single `core/authz` policy engine called from every service method and every WebSocket room join.
- **Caching:** results cached in Valkey under a per-workspace **permission epoch** that is bumped on any change.
- **Lists and search** filter by permission in SQL, never after pagination.

## Alternatives considered
- **PostgreSQL row-level security as the main mechanism.** Hard with pooled connections and complex inheritance. Kept as possible defense in depth.
- **External policy engines (OPA, Cerbos, OpenFGA).** Another service to run. The rules are small enough to keep in the app.

## Consequences
All rules live in one place, testable as a matrix. Cache invalidation is coarse (per workspace) but always correct.
