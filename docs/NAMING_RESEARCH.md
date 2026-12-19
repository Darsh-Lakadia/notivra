# Product Naming Research

| | |
|---|---|
| Status | **Decision deferred** by the owner (2026-12-16). Code stays brand-neutral until then ([ADR-0016](adr/0016-brand-neutral-identifiers.md)) |
| Research date | 2026-12-16 |
| Working name | "Notivra". **Not recommended as the final name** (see below) |

## 1. Method and what each status means

| Check | How it was done | What a result means |
|---|---|---|
| Existing products and similar brands | Live web searches by exact name and close spellings | "No obvious conflict found" means only that, **not** that the name is clear |
| Apple App Store and Google Play | `site:` searches | Same as above |
| Domains (.com, .app, .io) | **Registry RDAP lookups** (Verisign for .com, Google Registry for .app, Identity Digital for .io). A 404 means not registered | "Not registered" ≠ "available to buy". It may be reserved or premium, so **confirm at a registrar** |
| GitHub user/org | GitHub REST API (`/users/{name}`) | A 404 means the handle is unused |
| Social handles (X, Instagram, LinkedIn) | Web searches | **Not verified.** Search engines index these poorly. Check by hand |
| Trademarks | WIPO Global Brand Database and IP India: **not reachable by automation** (JavaScript app, and OTP plus captcha). Only aggregator sites were searched (Justia, Markinton, TrademarkElite) | **Trademark search not completed** |
| Legal clearance | — | **Not obtained.** That needs a trademark attorney's search in Nice classes 9 and 42 (in India and anywhere else you plan to operate) |

## 2. Results

| Name | Meaning | Existing conflicts | Similar brands | .com | .app | .io | GitHub | Trademark findings | Risk |
|---|---|---|---|---|---|---|---|---|---|
| Notivra | notes + "-vra" (coined) | **A live notes product at notivra.com**: "Notivra · Your notes stay local", a local AI note-taking and transcription app (Mac and Windows). Domain registered 2026-10-13 | Notivo, Notivx | registered | registered | free | taken | No filing seen; the name is in use | **High** |
| Scribora | scribe + aura | scribora.ai, an AI tool that turns notes into books ([listing](https://aisotools.com/tool/scribora)) | Scribe AI | registered | free | registered | taken | none seen | High |
| Noteloom | notes woven on a loom | The NoteLoom local-first notes app ([AlternativeTo](https://alternativeto.net/software/noteloom/)) | Loom | registered | registered | free | free | none seen | High |
| Mindory | mind + memory | Mindory: AI Planner, iOS ([App Store](https://apps.apple.com/lu/app/mindory-app/id6503987647)) | Mindora (US filings in classes 9 and 42) | registered | registered | free | taken | MINDORA nearby | High |
| Nestory | nest + story | 2+ iOS apps | Nestoria | registered | registered | registered | taken | US filings in classes 28 and 21 ([Markinton](https://markinton.com/trademark/nestory-99164953)) | Medium |
| Lumeno | lumen (light) | A lamp brand | Lumo, Lumene | registered | registered | registered | taken | US LUMENO mark for software ([Justia](https://trademark.justia.com/owners/lumeno-llc-2144333)), status unverified | Medium |
| Pagefold | a folded page | The "Page Fold" iOS app | FoldNotes | registered | registered | registered | taken | none seen | Medium |
| Noterra | note + terra | — | The **Notera** notes app (US filing) | registered | registered | registered | taken | NOTERA nearby | Medium |
| Zettla | from Zettelkasten | — | **Zettlr** | registered | free | free | taken | none seen | Medium |
| Vellumly | vellum (writing material) | — | **Vellum** (writing app) | registered | free | free | free | none seen | Medium |
| Ideaweave | weaving ideas together | — | iWeaver, ThinkWeave | registered | registered | free | free | none seen | Medium |
| Inkrell | ink + "-rell" | — | **Inkwell Notes**, Inkelle | **not registered** | free | free | free | INKWELL marks exist | Medium |
| Penloom | pen + loom | — | Penbook, Penloop | registered | free | free | free | none seen | Low |
| Inkvale | ink + vale (valley) | — | Inkflow | registered (no site found) | registered | free | free | none seen | Low |
| Ordinote | order + note | — | OrigNotes | registered | registered | free | free | none seen | Low |
| **Noteweft** | *weft*: the cross-threads that bind a weave, so notes woven into knowledge | — | ThinkWeave (loose) | **not registered** | registered | free | free | none seen | **Low** |
| **Orvanote** | coined "orva" + note; smooth, ownable | — | OrgaNote (loose) | **not registered** | **free** | **free** | free | none seen | **Low** |

## 3. Current recommendation

1. **Orvanote.** It's the only candidate with .com, .app and .io all unregistered and a free GitHub handle, and no conflicts were found. Pronounced "OR-va-note".
2. **Noteweft.** It has the strongest meaning, with .com and .io unregistered.

Both end in "-note", which describes the product. The distinctive part of the trademark is the coined prefix. If the product could grow beyond notes, consider coined names without "note".

## 4. Before deciding

1. Check the WIPO Global Brand Database and IP India by hand for classes 9 and 42.
2. Check the USPTO search, and the TSDR status of any nearby marks.
3. Check the X, Instagram and LinkedIn handles by hand.
4. Confirm the domain price at a registrar, and register it promptly.
5. Optionally, get an attorney clearance search before any commercial use.

After approval: write `BRAND_IDENTITY.md` (tagline, positioning, personality, naming rationale, logo, color and type direction) and apply the name through configuration ([ADR-0016](adr/0016-brand-neutral-identifiers.md)).
