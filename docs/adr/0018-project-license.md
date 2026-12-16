# ADR-0018: Project license

- **Status:** **Proposed**, awaiting the owner's choice
- **Date:** 2026-12-16

## Context
This is a personal, open-source project. A `LICENSE` file is needed before the repository is public or accepts contributions.

## Options
| License | Effect | Typical use |
|---|---|---|
| **MIT** | Very permissive. Anyone may use, modify and host, including closed forks | Simplest, widest adoption |
| **Apache-2.0** | Permissive, plus an explicit patent grant and trademark clause | Permissive, with stronger legal clarity |
| **AGPL-3.0** | Copyleft that also covers network use: anyone hosting a modified version must publish their source | Self-hostable apps that want to prevent closed SaaS forks |

## Recommendation
- **Apache-2.0:** permissive like MIT, with a patent grant and a trademark clause, which helps protect the future brand name.
- **AGPL-3.0** instead, if preventing closed hosted forks matters more than adoption.

All dependencies are permissive ([ADR-0014](0014-license-driven-dependency-choices.md)), so every option remains open.

## Consequences
No `LICENSE` file until the owner chooses. The README says "license to be chosen".
