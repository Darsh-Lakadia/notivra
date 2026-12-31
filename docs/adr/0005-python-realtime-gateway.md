# ADR-0005: Python realtime gateway (pycrdt + pycrdt-websocket)

- **Status:** Accepted. Spike S1 met criteria 1–3. For criterion 4 the owner relaxed the typing target (2026-12-19)
- **Date:** 2026-12-16

## Context
The mandated backend is Python. Yjs needs a server that speaks the y-websocket sync and awareness protocol, persists updates and fans them out across instances. The most proven Yjs server, Hocuspocus, is written in Node.

## Decision
- A FastAPI WebSocket gateway built on `pycrdt` and `pycrdt-websocket` (y-websocket protocol), running as its own `realtime` process.
- Updates are persisted to PostgreSQL **before** they are acknowledged, and fanned out over Valkey pub/sub.
- A second channel, `/ws/events`, carries typed workspace events.
- Socket.IO is not used.

## Spike S1 exit criteria
1. TipTap and `y-websocket` interoperate with the Python server: sync, awareness, reconnect.
2. 50 concurrent editors on one document and 500 open rooms on 1 vCPU, with p95 fan-out under 300 ms.
3. Killing the process mid-edit loses no acknowledged update.
4. A 20k-block document loads and syncs within the NFR-PERF-03 budget.

## Spike S1 outcome (2026-12-19)
Details: [spike-s1.md](../reports/spike-s1.md).
- Criteria 1–3 are met, so the Hocuspocus fallback isn't needed.
- Criterion 4 was not met: typing at 5k and 20k blocks exceeded the original NFR-PERF-03, which the owner then relaxed. The cause is in the browser, so it doesn't affect this decision.
- The gateway uses `pycrdt` with our own rooms instead of `pycrdt-websocket`, whose rooms broadcast before storing and never acknowledge.

## Built in Phase 6 (2026-12-31)
- Rooms authorize on joining and with every message. Edits are stored before they are acknowledged and passed to other gateways through Valkey.
- Three messages are added to the y-websocket protocol: stored (ACK), access and ping. The browser uses its own small client for it.
- A locked page, a page in the trash or a lost role makes the gateway send `can_view`, and the editor becomes read-only at once.

## Alternatives considered
- **Hocuspocus as a Node sidecar.** The fallback if S1 fails. That would be an architecture change and needs owner approval.
- **python-socketio.** Its extra protocol layer doesn't help, because Yjs has its own protocol.

## Consequences
Single-language backend with shared authorization code. The risk is maturity, which the spike mitigates.
