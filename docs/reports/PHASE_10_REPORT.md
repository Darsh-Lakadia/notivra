# Phase 10 report: export and import

2027-01-01. Milestones M10.1 to M10.3 are complete. Merged in pull request #9 after all seven CI checks passed.

## What works now

| Area | Features |
|---|---|
| PDF | A page, or a page and the pages inside it, as one PDF for reading and printing. Several pages get a cover and a table of contents with page numbers. Pictures are inside the file |
| Word | A `.docx` with headings, lists, to-dos, quotes, callouts, code, tables, pictures, links, colors and highlights. Each page starts on a new sheet |
| Markdown | GitHub-flavored Markdown with tables and task lists. Toggles become `<details>`. With files or pages inside, a ZIP with links between the files |
| HTML | Web pages in the app's style that open in any browser, offline. With files or pages inside, a ZIP |
| JSON | The content as the editor stores it, for other programs |
| Imports | Markdown, HTML, Word and PDF. From the sidebar as a new page, or into a page from its menu. Headings, lists, to-dos, tables, code, quotes, toggles, links and pictures come along. PDFs come over as text |
| Jobs | Exports and imports run in the background. The dialog shows when they are done, and the inbox says so too. Exports can be downloaded for 7 days |

## How it is protected

- Exports hold only the pages the person can open. Pages inside that are for people invited only are left out, and so are links to them, which show as "A page".
- Files go into an export only if they belong to the workspace and a page the person can see shows them.
- The PDF maker loads nothing from the network or the disk. It gets the export's own pictures only, so a page cannot make the server fetch an address.
- Imported files are read by a whitelist: only the elements that pages have become nodes, with links to web and mail addresses only. Scripts, styles, frames and event handlers never reach a page.
- Pictures inside an imported file are checked by their content before they become files of the page.
- Jobs are visible only to whoever started them. One person can have three unfinished jobs at a time, exports hold at most 500 pages and 500 MB of files, and imported files can have at most 50 MB.
- The permission matrix test covers the new endpoints for every role.

## Test results

From the last CI run of pull request #9, on the whole stack in Docker:

| Suite | Result |
|---|---|
| API, on real PostgreSQL, Valkey and S3 storage | 834 passed |
| Web components and logic | 274 passed |
| End to end, in a browser on the whole stack | 45 passed |
| Types, lint, import rules, dependency audit, image builds | Clean |

A contract test checks that every renderer handles every node and mark of the editor, and that the API's list of them matches the editor's schema, so a new block type cannot be forgotten in exports.

## Problems found while testing

| Problem | Fix |
|---|---|
| To-dos had no box in PDFs, because WeasyPrint draws no form fields | PDFs draw the box themselves |
| Pictures that Markdown puts inside a paragraph were dropped on import | A paragraph that holds a picture becomes the picture between its text |
| WeasyPrint needs HarfBuzz's subsetting library for fonts | The image and the CI job install it |

## Changes from the plan

See "Changes made during Phase 10" in the roadmap. The main ones: results are stored by key rather than as files of a page, imported HTML is read by a whitelist instead of being cleaned with nh3, PDFs are read with pypdfium2, database rows are exported as pages inside the database page, and an import fills a page instead of creating one.

## Open points

- PDF imports bring over text in paragraphs. Headings, lists, tables and pictures in PDFs are not recognized.
- Code in PDF and Word exports has no syntax colors, as in the editor.
- Database pages export their rows as pages, not as a table of values.
