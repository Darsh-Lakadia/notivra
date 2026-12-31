import * as decoding from "lib0/decoding";
import * as encoding from "lib0/encoding";
import { IndexeddbPersistence } from "y-indexeddb";
import {
  applyAwarenessUpdate,
  Awareness,
  encodeAwarenessUpdate,
  removeAwarenessStates,
} from "y-protocols/awareness";
import * as Y from "yjs";

import type { AccessLevel } from "@/lib/api/generated/types.gen";
import { clearUnsaved, getUnsaved, localDocumentName, markUnsaved } from "@/lib/local-documents";

// The protocol of apps/api/app/realtime/protocol.py.
const SYNC = 0;
const AWARENESS = 1;
const ACK = 100;
const ACCESS = 101;
const PING = 102;
const SYNC_STEP_1 = 0;
const SYNC_STEP_2 = 1;
const SYNC_UPDATE = 2;

const PROBLEMS: Partial<Record<number, Problem>> = {
  4400: "rejected",
  4401: "signed_out",
  4403: "rejected",
  4404: "no_access",
};

const FIRST_RETRY = 500;
const LAST_RETRY = 30_000;
const PING_INTERVAL = 20_000;
const PONG_TIMEOUT = 10_000;
// After this, "Saving" would be an empty promise.
const SAVE_TIMEOUT = 10_000;
// From this attempt on, the interruption is worth mentioning.
const NOTICED_ATTEMPTS = 3;
const LOCAL_TIMEOUT = 3_000;
// Somebody who just came hears from the others within this, and not all at the same moment.
const ANNOUNCE_DELAY = 300;

/** Who is on the page, as the others see them. */
export interface Person {
  id: string;
  name: string;
  color: string;
}

/** Why trying to connect again would not help. */
export type Problem = "rejected" | "signed_out" | "no_access";

export type SaveStatus = "saved" | "saving" | "synchronizing" | "offline" | "failed";

export interface DocumentState {
  /** Whether the content is complete, from the server or from an earlier visit. */
  ready: boolean;
  status: SaveStatus;
  /** Whether this device has changes that the server has not confirmed. */
  unsaved: boolean;
  /** What the server allows. Null until it has answered. */
  access: AccessLevel | null;
  problem: Problem | null;
}

export const INITIAL_STATE: DocumentState = {
  ready: false,
  status: "synchronizing",
  unsaved: false,
  access: null,
  problem: null,
};

const mayEdit = (access: AccessLevel | null) => access === "can_edit" || access === "full_access";

/**
 * Keeps one page in step with this device and the server.
 *
 * A change is written to the device first and then sent. It counts as saved when the server has
 * confirmed it. After an interruption, both sides compare what they have and exchange the rest.
 */
export class DocumentConnection {
  readonly doc = new Y.Doc();
  readonly title = this.doc.getText("title");
  readonly content = this.doc.getXmlFragment("default");
  /** Who else is here, and where their cursor is. Not stored, and not part of the content. */
  readonly awareness = new Awareness(this.doc);

  #state = INITIAL_STATE;
  readonly #id = crypto.randomUUID();
  readonly #previousOwner: string | null;
  readonly #userId: string;
  readonly #pageId: string;
  readonly #onChange: (state: DocumentState) => void;
  readonly #local: IndexeddbPersistence;

  #socket: WebSocket | null = null;
  // About the current socket only.
  #sent = 0;
  #acknowledged = 0;
  #exchanging = false;
  #received = false;

  #complete = false;
  #slow = false;
  #attempts = 0;
  #closing = false;
  #destroyed = false;
  #retryTimer: number | undefined;
  #saveTimer: number | undefined;
  #pingTimer: number | undefined;
  #pongTimer: number | undefined;
  #announceTimer: number | undefined;
  readonly #isSeen: boolean;

  /** Without `person`, the others do not see this connection, as for sending in the background. */
  constructor(
    userId: string,
    pageId: string,
    onChange: (state: DocumentState) => void,
    person?: Person,
  ) {
    this.#userId = userId;
    this.#pageId = pageId;
    this.#onChange = onChange;
    this.#previousOwner = getUnsaved(userId, pageId);
    this.#state = { ...INITIAL_STATE, unsaved: this.#previousOwner !== null };
    this.doc.on("update", this.#handleUpdate);
    this.#isSeen = person !== undefined;
    this.awareness.setLocalState(person ? { user: person } : null);
    this.awareness.on("update", this.#handleAwareness);
    this.#local = new IndexeddbPersistence(localDocumentName(userId, pageId), this.doc);
    window.addEventListener("online", this.retry);
    window.addEventListener("offline", this.#handleOffline);
    document.addEventListener("visibilitychange", this.#handleVisibility);
    void this.#start();
  }

  get state(): DocumentState {
    return this.#state;
  }

  /** Leave the page. What was just typed is still confirmed, if that is possible soon. */
  close(): void {
    if (this.#state.status !== "saving") {
      this.destroy();
      return;
    }
    this.#closing = true;
    window.setTimeout(() => this.destroy(), SAVE_TIMEOUT);
  }

  destroy(): void {
    if (this.#destroyed) return;
    this.#destroyed = true;
    this.#stopTimers();
    window.clearTimeout(this.#retryTimer);
    window.clearTimeout(this.#announceTimer);
    // Tells the others at once. The server would also tell them when the socket closes.
    this.awareness.setLocalState(null);
    this.awareness.destroy();
    window.removeEventListener("online", this.retry);
    window.removeEventListener("offline", this.#handleOffline);
    document.removeEventListener("visibilitychange", this.#handleVisibility);
    this.#socket?.close();
    this.#socket = null;
    // Also stops the local copy, after it has written everything.
    this.doc.destroy();
  }

  /** Connect now, for example because the user asked for it. */
  retry = (): void => {
    if (this.#destroyed || this.#socket || this.#state.problem === "no_access") return;
    this.#attempts = 0;
    this.#refresh({ problem: null });
    this.#connect();
  };

  /** Give up the changes that the server does not accept. */
  async discard(): Promise<void> {
    clearUnsaved(this.#userId, this.#pageId);
    await this.#local.clearData();
    this.#refresh({ unsaved: false });
  }

  async #start(): Promise<void> {
    // Some browsers have no storage in private windows. Nothing is kept locally then.
    const timeout = new Promise((resolve) => window.setTimeout(resolve, LOCAL_TIMEOUT));
    await Promise.race([this.#local.whenSynced, timeout]);
    if (this.#destroyed) return;
    if (this.#local.synced) this.#complete = (await this.#local.get("complete")) === 1;
    if (this.#destroyed) return;
    this.#connect();
    this.#refresh();
  }

  // --- Changes ---

  #handleUpdate = (update: Uint8Array, origin: unknown): void => {
    if (origin === this) return;
    if (origin !== this.#local) {
      markUnsaved(this.#userId, this.#pageId, this.#id);
      this.#refresh({ unsaved: true });
    }
    // Earlier ones are part of the first exchange.
    if (this.#exchanging) this.#sendUpdate(SYNC_UPDATE, update);
  };

  #sendUpdate(step: typeof SYNC_STEP_2 | typeof SYNC_UPDATE, update: Uint8Array): void {
    this.#sent += 1;
    this.#send((encoder) => {
      encoding.writeVarUint(encoder, SYNC);
      encoding.writeVarUint(encoder, step);
      encoding.writeVarUint8Array(encoder, update);
    });
    this.#saveTimer ??= window.setTimeout(() => {
      this.#slow = true;
      this.#refresh();
    }, SAVE_TIMEOUT);
    this.#refresh();
  }

  // --- Who is here ---

  #handleAwareness = (
    { added, updated, removed }: { added: number[]; updated: number[]; removed: number[] },
    origin: unknown,
  ): void => {
    if (!this.#isSeen) return;
    if (origin === this) {
      // Somebody who just came does not know about this device yet. The server keeps nothing.
      if (added.some((id) => id !== this.doc.clientID)) this.#announceSoon();
      return;
    }
    if (origin === "local") this.#sendAwareness([...added, ...updated, ...removed]);
  };

  #announceSoon(): void {
    window.clearTimeout(this.#announceTimer);
    this.#announceTimer = window.setTimeout(
      () => this.#announce(),
      ANNOUNCE_DELAY * (1 + Math.random()),
    );
  }

  /** Tell the others who is here. A connection in the background stays unseen. */
  #announce(): void {
    if (this.awareness.getLocalState()) this.#sendAwareness([this.doc.clientID]);
  }

  #sendAwareness(clients: number[]): void {
    if (this.#socket?.readyState !== WebSocket.OPEN || clients.length === 0) return;
    const update = encodeAwarenessUpdate(this.awareness, clients);
    this.#send((encoder) => {
      encoding.writeVarUint(encoder, AWARENESS);
      encoding.writeVarUint8Array(encoder, update);
    });
  }

  /** The others are unknown while there is no connection. */
  #forgetOthers(): void {
    const others = [...this.awareness.getStates().keys()].filter((id) => id !== this.doc.clientID);
    if (others.length > 0) removeAwarenessStates(this.awareness, others, this);
  }

  // --- The socket ---

  #connect(): void {
    window.clearTimeout(this.#retryTimer);
    if (!navigator.onLine) {
      this.#refresh();
      return;
    }
    const url = new URL(`/ws/doc/${this.#pageId}`, window.location.href);
    url.protocol = url.protocol.replace("http", "ws");
    const socket = new WebSocket(url);
    socket.binaryType = "arraybuffer";
    this.#socket = socket;
    this.#sent = 0;
    this.#acknowledged = 0;
    this.#exchanging = false;
    this.#received = false;

    // Events of a socket that was given up can still arrive.
    const ifCurrent =
      <T>(handle: (event: T) => void) =>
      (event: T) => {
        if (this.#socket === socket) handle(event);
      };
    socket.onopen = ifCurrent(() => {
      this.#send((encoder) => {
        encoding.writeVarUint(encoder, SYNC);
        encoding.writeVarUint(encoder, SYNC_STEP_1);
        encoding.writeVarUint8Array(encoder, Y.encodeStateVector(this.doc));
      });
      this.#pingTimer = window.setInterval(this.#ping, PING_INTERVAL);
      this.#announce();
    });
    socket.onmessage = ifCurrent(({ data }: MessageEvent<ArrayBuffer>) => {
      window.clearTimeout(this.#pongTimer);
      this.#handleMessage(new Uint8Array(data));
    });
    socket.onclose = ifCurrent(({ code }: CloseEvent) => this.#handleClose(PROBLEMS[code] ?? null));
  }

  #send(write: (encoder: encoding.Encoder) => void): void {
    const encoder = encoding.createEncoder();
    write(encoder);
    // While it is closing, the browser drops the message. The next exchange includes it.
    this.#socket?.send(encoding.toUint8Array(encoder) as Uint8Array<ArrayBuffer>);
  }

  #handleMessage(message: Uint8Array): void {
    const decoder = decoding.createDecoder(message);
    switch (decoding.readVarUint(decoder)) {
      case ACCESS:
        this.#handleAccess(decoding.readVarString(decoder) as AccessLevel);
        break;
      case SYNC:
        this.#handleSync(decoder);
        break;
      case ACK:
        this.#handleAcknowledged(decoding.readVarUint(decoder));
        break;
      case AWARENESS:
        applyAwarenessUpdate(this.awareness, decoding.readVarUint8Array(decoder), this);
        break;
    }
  }

  #handleSync(decoder: decoding.Decoder): void {
    const step = decoding.readVarUint(decoder);
    const content = decoding.readVarUint8Array(decoder);
    if (step === SYNC_STEP_1) {
      // Somebody who may only read has nothing to send.
      if (!mayEdit(this.#state.access)) return;
      this.#exchanging = true;
      this.#sendUpdate(SYNC_STEP_2, Y.encodeStateAsUpdate(this.doc, content));
      return;
    }
    Y.applyUpdate(this.doc, content, this);
    if (step === SYNC_STEP_2) {
      this.#received = true;
      this.#attempts = 0;
      if (!this.#complete) {
        this.#complete = true;
        void this.#local.set("complete", 1);
      }
      this.#refresh();
    }
  }

  #handleAccess(access: AccessLevel): void {
    const before = this.#state.access;
    this.#refresh({ access });
    if (!mayEdit(access)) this.#exchanging = false;
    // What was made before the access ended was not sent, so start over with an exchange.
    else if (this.#received && !mayEdit(before)) this.#reconnect();
  }

  #handleAcknowledged(count: number): void {
    this.#acknowledged = count;
    if (count < this.#sent) return;
    window.clearTimeout(this.#saveTimer);
    this.#saveTimer = undefined;
    this.#slow = false;
    // Another tab that was opened later may still have changes of its own.
    const owner = getUnsaved(this.#userId, this.#pageId);
    if (owner === this.#id || owner === this.#previousOwner) {
      clearUnsaved(this.#userId, this.#pageId);
    }
    this.#refresh({ unsaved: false });
    if (this.#closing) this.destroy();
  }

  #handleClose(problem: Problem | null): void {
    this.#socket = null;
    this.#forgetOthers();
    this.#exchanging = false;
    this.#received = false;
    this.#stopTimers();
    this.#attempts += 1;
    this.#refresh({ problem });
    if (problem === "no_access" && !this.#state.unsaved) void this.discard();
    if (problem || this.#destroyed) return;
    const delay = Math.min(FIRST_RETRY * 2 ** (this.#attempts - 1), LAST_RETRY);
    // Spread out, so that a server that comes back does not get everyone at once.
    this.#retryTimer = window.setTimeout(() => this.#connect(), delay * (0.5 + Math.random() / 2));
  }

  #reconnect(): void {
    const socket = this.#socket;
    this.#handleClose(null);
    socket?.close();
    this.retry();
  }

  #ping = (): void => {
    this.#send((encoder) => encoding.writeVarUint(encoder, PING));
    window.clearTimeout(this.#pongTimer);
    // A connection can be dead without the browser noticing, for example after a change of network.
    this.#pongTimer = window.setTimeout(() => this.#reconnect(), PONG_TIMEOUT);
  };

  #handleVisibility = (): void => {
    if (document.visibilityState !== "visible") return;
    if (this.#socket?.readyState === WebSocket.OPEN) this.#ping();
    else this.retry();
  };

  #handleOffline = (): void => {
    if (!this.#socket) return;
    const socket = this.#socket;
    this.#handleClose(null);
    socket.close();
  };

  #stopTimers(): void {
    window.clearInterval(this.#pingTimer);
    window.clearTimeout(this.#pongTimer);
    window.clearTimeout(this.#saveTimer);
    this.#saveTimer = undefined;
    this.#slow = false;
  }

  // --- The state for the user interface ---

  #refresh(changes: Partial<DocumentState> = {}): void {
    const next = { ...this.#state, ...changes, ready: this.#complete };
    next.status = this.#getStatus(next);
    const keys = Object.keys(next) as (keyof DocumentState)[];
    if (keys.every((key) => next[key] === this.#state[key])) return;
    this.#state = next;
    if (!this.#destroyed && !this.#closing) this.#onChange(next);
  }

  #getStatus({ unsaved, problem, access }: DocumentState): SaveStatus {
    if (unsaved && (problem || (access && !mayEdit(access)))) return "failed";
    if (!this.#socket) {
      if (!navigator.onLine) return "offline";
      if (this.#attempts < NOTICED_ATTEMPTS && !problem) return "synchronizing";
      return unsaved ? "failed" : "offline";
    }
    if (!this.#received) {
      if (this.#attempts < NOTICED_ATTEMPTS) return "synchronizing";
      return unsaved ? "failed" : "offline";
    }
    if (this.#acknowledged >= this.#sent) return "saved";
    return this.#slow ? "failed" : "saving";
  }
}
