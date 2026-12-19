# ADR-0001: Record architecture decisions

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
This project is long-running and built in phases. Decisions and their reasons need to outlive any one conversation or contributor.

## Decision
- Significant decisions are recorded as ADRs in `docs/adr/NNNN-title.md`, with Status, Context, Decision, Alternatives and Consequences sections, and indexed in `/ARCHITECTURE_DECISIONS.md`.
- An ADR is never rewritten after acceptance. A new ADR supersedes it.
- Any significant architecture change during development needs a new ADR and the owner's approval before implementation.

## Consequences
Rationale is easy to find, and reviews can refer to ADR numbers. Writing ADRs takes a small amount of extra time.
