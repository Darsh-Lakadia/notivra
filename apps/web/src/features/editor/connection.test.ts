import "fake-indexeddb/auto";

import * as decoding from "lib0/decoding";
import * as encoding from "lib0/encoding";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Awareness, encodeAwarenessUpdate } from "y-protocols/awareness";
import * as Y from "yjs";

import { getUnsaved } from "@/lib/local-documents";

import { DocumentConnection, type DocumentState } from "./connection";

/** The gateway's side of a connection, with a document of its own. */
class FakeSocket {
  static readonly OPEN = 1;
  static all: FakeSocket[] = [];
  static get last(): FakeSocket {
    return FakeSocket.all.at(-1)!;
  }

  readyState = 0;
  binaryType = "";
  onopen?: () => void;
  onmessage?: (event: { data: ArrayBuffer }) => void;
  onclose?: (event: { code: number }) => void;
  received = 0;
  pings = 0;
  /** Awareness updates, as the server would pass them on. */
  awareness: Uint8Array[] = [];

  constructor(readonly url: URL) {
    FakeSocket.all.push(this);
  }

  accept(server: Y.Doc, access = "can_edit"): void {
    this.readyState = FakeSocket.OPEN;
    this.setAccess(access);
    this.#emit((encoder) => {
      encoding.writeVarUint(encoder, 0);
      encoding.writeVarUint(encoder, 0);
      encoding.writeVarUint8Array(encoder, Y.encodeStateVector(server));
    });
    this.onopen?.();
    this.#server = server;
    this.#queue.forEach((message) => this.send(message));
  }

  #server: Y.Doc | null = null;
  readonly #queue: Uint8Array[] = [];

  send(message: Uint8Array): void {
    if (!this.#server) {
      this.#queue.push(message);
      return;
    }
    const decoder = decoding.createDecoder(message);
    const type = decoding.readVarUint(decoder);
    if (type === 102) {
      this.pings += 1;
      return;
    }
    if (type === 1) {
      this.awareness.push(decoding.readVarUint8Array(decoder));
      return;
    }
    const step = decoding.readVarUint(decoder);
    const content = decoding.readVarUint8Array(decoder);
    if (step === 0) {
      const reply = Y.encodeStateAsUpdate(this.#server, content);
      this.#emit((encoder) => {
        encoding.writeVarUint(encoder, 0);
        encoding.writeVarUint(encoder, 1);
        encoding.writeVarUint8Array(encoder, reply);
      });
    } else {
      this.received += 1;
      Y.applyUpdate(this.#server, content);
    }
  }

  setAccess(access: string): void {
    this.#emit((encoder) => {
      encoding.writeVarUint(encoder, 101);
      encoding.writeVarString(encoder, access);
    });
  }

  /** Somebody else's awareness update. */
  relayAwareness(update: Uint8Array): void {
    this.#emit((encoder) => {
      encoding.writeVarUint(encoder, 1);
      encoding.writeVarUint8Array(encoder, update);
    });
  }

  acknowledge(): void {
    this.#emit((encoder) => {
      encoding.writeVarUint(encoder, 100);
      encoding.writeVarUint(encoder, this.received);
    });
  }

  close(): void {
    this.readyState = 3;
  }

  drop(code = 1006): void {
    this.readyState = 3;
    this.onclose?.({ code });
  }

  #emit(write: (encoder: encoding.Encoder) => void): void {
    const encoder = encoding.createEncoder();
    write(encoder);
    this.onmessage?.({ data: encoding.toUint8Array(encoder).slice().buffer as ArrayBuffer });
  }
}

const USER = "user";
let page: string;
let online: boolean;
let open: DocumentConnection[];

beforeEach(() => {
  page = crypto.randomUUID();
  online = true;
  open = [];
  FakeSocket.all = [];
  vi.stubGlobal("WebSocket", FakeSocket);
  vi.spyOn(navigator, "onLine", "get").mockImplementation(() => online);
});

afterEach(() => {
  open.forEach((connection) => connection.destroy());
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.useRealTimers();
  localStorage.clear();
});

async function connect(): Promise<{ connection: DocumentConnection; states: DocumentState[] }> {
  const states: DocumentState[] = [];
  const sockets = FakeSocket.all.length;
  const connection = new DocumentConnection(USER, page, (state) => states.push(state));
  open.push(connection);
  if (online) await vi.waitFor(() => expect(FakeSocket.all).toHaveLength(sockets + 1));
  else await vi.waitFor(() => expect(states).not.toHaveLength(0));
  return { connection, states };
}

function serverDocument(title: string): Y.Doc {
  const doc = new Y.Doc();
  doc.getText("title").insert(0, title);
  return doc;
}

it("loads the content and says saved only after the server has confirmed", async () => {
  const server = serverDocument("Plan");
  const { connection } = await connect();
  expect(connection.state).toMatchObject({ ready: false, status: "synchronizing" });

  FakeSocket.last.accept(server);
  expect(connection.title.toString()).toBe("Plan");
  expect(connection.state).toMatchObject({ ready: true, access: "can_edit", status: "saving" });
  FakeSocket.last.acknowledge();
  expect(connection.state).toMatchObject({ status: "saved", unsaved: false });

  connection.title.insert(4, " B");
  expect(server.getText("title").toString()).toBe("Plan B");
  expect(connection.state).toMatchObject({ status: "saving", unsaved: true });
  expect(getUnsaved(USER, page)).not.toBeNull();
  FakeSocket.last.acknowledge();
  expect(connection.state).toMatchObject({ status: "saved", unsaved: false });
  expect(getUnsaved(USER, page)).toBeNull();
  // Nobody sees a connection that was opened without a person.
  expect(FakeSocket.last.awareness).toHaveLength(0);
});

it("tells the others who is here, and forgets them while there is no connection", async () => {
  const sockets = FakeSocket.all.length;
  const person = { id: USER, name: "Ada", color: "#9065b0" };
  const connection = new DocumentConnection(USER, page, () => undefined, person);
  open.push(connection);
  await vi.waitFor(() => expect(FakeSocket.all).toHaveLength(sockets + 1));
  const socket = FakeSocket.last;
  socket.accept(serverDocument("Plan"));
  expect(socket.awareness).toHaveLength(1);

  // Somebody who comes later hears about Ada soon after.
  const other = new Awareness(new Y.Doc());
  other.setLocalState({ user: { id: "bob", name: "Bob", color: "#448361" } });
  socket.relayAwareness(encodeAwarenessUpdate(other, [other.clientID]));
  expect(connection.awareness.getStates().get(other.clientID)).toMatchObject({
    user: { name: "Bob" },
  });
  await vi.waitFor(() => expect(socket.awareness).toHaveLength(2));

  socket.drop();
  expect(connection.awareness.getStates().has(other.clientID)).toBe(false);
  other.destroy();
});

it("sends what was written offline, also after the tab was closed", async () => {
  const server = serverDocument("Plan");
  const first = await connect();
  FakeSocket.last.accept(server);
  FakeSocket.last.acknowledge();

  online = false;
  window.dispatchEvent(new Event("offline"));
  expect(first.connection.state.status).toBe("offline");
  first.connection.title.insert(0, "Offline ");
  await new Promise((resolve) => setTimeout(resolve, 50));
  first.connection.destroy();
  expect(server.getText("title").toString()).toBe("Plan");

  const second = await connect();
  await vi.waitFor(() => expect(second.connection.state.ready).toBe(true));
  expect(second.connection.title.toString()).toBe("Offline Plan");
  expect(second.connection.state).toMatchObject({ status: "offline", unsaved: true });

  online = true;
  window.dispatchEvent(new Event("online"));
  FakeSocket.last.accept(server);
  FakeSocket.last.acknowledge();
  expect(server.getText("title").toString()).toBe("Offline Plan");
  expect(second.connection.state).toMatchObject({ status: "saved", unsaved: false });
  expect(getUnsaved(USER, page)).toBeNull();
});

it("connects again by itself and reports a longer interruption", async () => {
  const server = serverDocument("Plan");
  const { connection } = await connect();
  FakeSocket.last.accept(server);
  FakeSocket.last.acknowledge();
  vi.useFakeTimers();

  FakeSocket.last.drop();
  connection.title.insert(0, "My ");
  expect(connection.state.status).toBe("synchronizing");
  for (const attempt of [2, 3]) {
    vi.advanceTimersByTime(30_000);
    expect(FakeSocket.all).toHaveLength(attempt);
    FakeSocket.last.drop();
  }
  expect(connection.state.status).toBe("failed");

  vi.advanceTimersByTime(30_000);
  FakeSocket.last.accept(server);
  FakeSocket.last.acknowledge();
  expect(connection.state).toMatchObject({ status: "saved", unsaved: false });
  expect(server.getText("title").toString()).toBe("My Plan");
});

it("reports when the server does not confirm for a while", async () => {
  const { connection } = await connect();
  FakeSocket.last.accept(serverDocument(""));
  FakeSocket.last.acknowledge();
  vi.useFakeTimers();
  connection.title.insert(0, "x");
  vi.advanceTimersByTime(10_000);
  expect(connection.state.status).toBe("failed");
  FakeSocket.last.acknowledge();
  expect(connection.state.status).toBe("saved");
});

it("notices a dead connection", async () => {
  const server = serverDocument("");
  vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
  await connect();
  const socket = FakeSocket.last;
  vi.useFakeTimers();
  socket.accept(server);
  vi.advanceTimersByTime(20_000);
  expect(socket.pings).toBe(1);
  vi.advanceTimersByTime(10_000);
  expect(FakeSocket.all).toHaveLength(2);
});

it("keeps changes that the server no longer accepts", async () => {
  const server = serverDocument("Plan");
  const { connection } = await connect();
  FakeSocket.last.accept(server);
  FakeSocket.last.acknowledge();

  online = false;
  window.dispatchEvent(new Event("offline"));
  connection.title.insert(0, "Offline ");
  online = true;
  window.dispatchEvent(new Event("online"));
  FakeSocket.last.accept(server, "can_view");
  expect(server.getText("title").toString()).toBe("Plan");
  expect(connection.state).toMatchObject({ status: "failed", unsaved: true, access: "can_view" });

  // The access comes back.
  FakeSocket.last.setAccess("can_edit");
  FakeSocket.last.accept(server);
  FakeSocket.last.acknowledge();
  expect(server.getText("title").toString()).toBe("Offline Plan");
  expect(connection.state).toMatchObject({ status: "saved", unsaved: false });
});

it("stops when the page is gone", async () => {
  const { connection } = await connect();
  FakeSocket.last.accept(serverDocument("Plan"));
  FakeSocket.last.acknowledge();
  FakeSocket.last.drop(4404);
  expect(connection.state).toMatchObject({ problem: "no_access", unsaved: false });
  connection.retry();
  expect(FakeSocket.all).toHaveLength(1);
});

it("waits for the confirmation before it closes", async () => {
  const server = serverDocument("");
  const { connection, states } = await connect();
  const socket = FakeSocket.last;
  socket.accept(server);
  socket.acknowledge();
  connection.title.insert(0, "last words");
  connection.close();
  const count = states.length;
  expect(socket.readyState).toBe(FakeSocket.OPEN);
  socket.acknowledge();
  expect(socket.readyState).toBe(3);
  expect(getUnsaved(USER, page)).toBeNull();
  expect(states).toHaveLength(count);
});
