# Spike S1: realtime gateway and long documents

**Date:** 2026-12-19 · **Decides:** [ADR-0005](../adr/0005-python-realtime-gateway.md), NFR-PERF-03 · **Code:** `spikes/s1`

## Result

**The Python gateway works. Typing in very long documents misses its target.** The typing delay comes from the browser editor, so switching to Hocuspocus would not help.

| # | Criterion | Result |
|---|---|---|
| 1 | TipTap and `y-websocket` work with the Python server | **Met** |
| 2 | 50 editors on one document plus 500 open rooms on 1 CPU, p95 under 300 ms | **Met:** 222 and 255 ms in two runs |
| 3 | Killing the server loses no acknowledged edit | **Met:** 0 of 14,587 lost over 20 kills |
| 4 | A 20k-block document loads and syncs within the NFR-PERF-03 budget | **Not met:** it loads in about 1 s, but typing is too slow |

## Server

The gateway collects edits for 50 ms, stores them in PostgreSQL with one statement, then broadcasts and acknowledges them. Valkey passes them to other instances.

Two findings change the design:

- **We write our own rooms on `pycrdt`.** The stock room in `pycrdt-websocket` broadcasts before it stores and never acknowledges, so it can't guarantee that "Saved" is true. Our version also sends an acknowledgement message, which the standard `y-websocket` client accepts.
- **All rooms must share one write loop.** With one loop per room, the same load had a p95 of 4,000 ms. Sharing one brought it to about 240 ms.

| Load on one CPU | p95 delay |
|---|---|
| 50 editors + 500 rooms (target) | 222–255 ms |
| Same load over two gateways | 306–319 ms |
| 100 editors + 500 rooms | 431–471 ms |
| 50 editors + 1,000 rooms | 480–546 ms |

So the target load is also roughly the limit of one CPU. Each quiet room had two people typing every two seconds. Clients, database and gateways shared one laptop, which makes these numbers pessimistic. No run lost an edit or ended with differing documents.

After the kill test, all 15,151 typed edits were stored exactly once, including those typed while the server was down.

## Typing in long documents

Median time from key press to painted character, with off-screen blocks skipped (`content-visibility`). Laptop: Core i5-1345U, headless Chromium.

| Blocks | Target | Today | With our experimental patch |
|---|---|---|---|
| 1,000 | | 9 ms | 7 ms |
| 2,000 | | 12 ms | 9 ms |
| 5,000 | 16 ms | 34–42 ms | 18–24 ms |
| 20,000 | 50 ms | 137–167 ms | 48–88 ms |

The ranges are the spread between runs; the laptop was not idle. The 1,000 and 2,000-block rows have only one or two runs.

Where the time goes per key press at 20,000 blocks:

1. **The TipTap–Yjs binding** scans every block several times: 88 ms of script. The patch (44 added lines, `spikes/s1/client/patches`) finds the edited block directly: 10 ms.
2. **`content-visibility` on every block** costs 25–50 ms, because the browser watches each block separately. Leaving it out is slower still.
3. **Layout and painting** of 20,000 elements: 10–20 ms.

Points 2 and 3 grow with the number of elements on the page. Getting below them needs fewer elements, for example by not rendering distant parts of the document.

## Not tested

- Firefox, Safari and phones.
- Typing in a long document while many others edit it.
- Valkey or PostgreSQL failing during use. If a Valkey message is lost, another instance misses that edit until it reloads the room. M6.1 must repair this from the database.
- The patch against every editing operation. It passed the interoperability test only.

## Options for the typing target

**Decision (2026-12-19): option A.**

- **A. Keep the gateway, relax the target (recommended).** New target: median under 16 ms up to 2,000 blocks, under 50 ms at 5,000; longer documents work but feel slower. M6.7 then brings in the patch, offers it to TipTap, and measures again. A typical page has far fewer than 2,000 blocks.
- **B. Keep the target.** M6.7 must also stop rendering distant blocks. That is a large, risky change to the editor and affects search within the page, selection and accessibility.
