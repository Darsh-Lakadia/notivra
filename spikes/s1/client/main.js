// Spike S1: a plain TipTap editor on the Python gateway, through the stock y-websocket provider.
import { Editor } from "@tiptap/core";
import Collaboration from "@tiptap/extension-collaboration";
import CollaborationCaret from "@tiptap/extension-collaboration-caret";
import StarterKit from "@tiptap/starter-kit";
import { yDocToProsemirrorJSON } from "@tiptap/y-tiptap";
import * as decoding from "lib0/decoding";
import { WebsocketProvider } from "y-websocket";
import * as Y from "yjs";

const ACK = 100;
const params = new URLSearchParams(location.search);
document.body.classList.toggle("skip-offscreen", params.get("skip") === "1");
document.body.classList.toggle("contain-blocks", params.get("contain") === "1");

const ydoc = new Y.Doc();
const provider = new WebsocketProvider("ws://127.0.0.1:58100/ws/doc", params.get("doc"), ydoc, {
  disableBc: true, // Otherwise tabs of one browser talk to each other and bypass the server.
});

const spike = { provider, ydoc, acknowledged: 0 };
provider.messageHandlers[ACK] = (_encoder, decoder) => {
  spike.acknowledged = decoding.readVarUint(decoder);
};
provider.on("sync", (synced) => {
  if (synced) spike.syncedAt ??= performance.now();
});

const element = document.getElementById("editor");
if (params.get("local") === "1") {
  // The floor: the same document in TipTap alone, without the Yjs binding.
  await new Promise((resolve) => provider.once("sync", resolve));
  const content = yDocToProsemirrorJSON(ydoc, "default");
  provider.destroy();
  spike.editor = new Editor({ element, extensions: [StarterKit], content });
} else {
  spike.editor = new Editor({
    element,
    extensions: [
      StarterKit.configure({ undoRedo: false }),
      Collaboration.configure({ document: ydoc }),
      CollaborationCaret.configure({
        provider,
        user: { name: params.get("name") ?? "someone", color: "#3b5bdb" },
      }),
    ],
  });
}
window.spike = spike;
