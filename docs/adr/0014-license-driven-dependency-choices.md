# ADR-0014: License-driven dependency choices

- **Status:** Accepted
- **Date:** 2026-12-16

## Context
The project is open source and hasn't picked a license yet ([ADR-0018](0018-project-license.md)). Copyleft or source-available dependencies in the core would limit the license choice and the users' rights.

## Decision
| Instead of | Use | Reason |
|---|---|---|
| Redis 8 (AGPL/SSPL/RSAL) | **Valkey** (BSD-3) | Same protocol and client |
| MinIO (community edition archived in Feb 2026, AGPL) | **SeaweedFS** (Apache-2.0) for local development; any S3 provider in production | MinIO is maintained no longer; code uses only the S3 API |
| PyMuPDF (AGPL) | **pdfplumber** (MIT) + **pypdfium2** (Apache/BSD) | License |
| TipTap Pro / Cloud | Open-source TipTap extensions only; comments and history built by us | No proprietary dependency |

CI runs `pip-licenses` and `license-checker` with an allowlist: MIT, BSD, Apache-2.0, ISC, PSF, MPL-2.0 (weak copyleft, file-level).

Added in Phase 10: MPL-1.1, for Pyphen, which WeasyPrint uses for hyphenation. Pyphen is offered under GPL-2.0+, LGPL-2.1+ or MPL-1.1, and the project uses it under MPL-1.1, which, like MPL-2.0, applies to Pyphen's own files only.

## Consequences
Every project license remains possible. A few features (comments, history) are built in-house.
