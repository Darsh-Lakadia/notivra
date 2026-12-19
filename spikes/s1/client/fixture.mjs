// Creates a document with a given number of blocks and stores it through the gateway.
// Usage: node fixture.mjs NAME BLOCKS
import { getSchema } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import { prosemirrorJSONToYDoc } from "@tiptap/y-tiptap";
import * as decoding from "lib0/decoding";
import { WebsocketProvider } from "y-websocket";
import * as Y from "yjs";

const WORDS =
  "the team keeps notes about every project decision so that new people can find out why things work this way".split(" ");
const [name, count] = [process.argv[2], Number(process.argv[3])];

const sentence = (seed, length) =>
  Array.from({ length }, (_, i) => WORDS[(seed * 7 + i * 3) % WORDS.length]).join(" ");

function paragraph(n) {
  const content = [{ type: "text", text: `${sentence(n, 15)} ` }];
  if (n % 3 === 0) content.push({ type: "text", text: sentence(n, 4), marks: [{ type: "bold" }] });
  content.push({ type: "text", text: ` ${sentence(n + 5, 10)}.` });
  return { type: "paragraph", content };
}

/** Mostly paragraphs, with a heading every 10 blocks and some lists, quotes and code. */
function blocks(total) {
  const result = [];
  for (let n = 0; n < total; ) {
    if (n % 10 === 0) {
      const attrs = { level: n % 100 === 0 ? 1 : 2 };
      result.push({ type: "heading", attrs, content: [{ type: "text", text: sentence(n, 5) }] });
      n += 1;
    } else if (n % 10 === 4 && total - n >= 3) {
      const items = [n, n + 1, n + 2].map((i) => ({ type: "listItem", content: [paragraph(i)] }));
      result.push({ type: "bulletList", content: items });
      n += 3;
    } else if (n % 50 === 8) {
      const text = "def total(items):\n    return sum(item.price for item in items)";
      result.push({ type: "codeBlock", content: [{ type: "text", text }] });
      n += 1;
    } else {
      result.push(paragraph(n));
      n += 1;
    }
  }
  return result;
}

const schema = getSchema([StarterKit.configure({ undoRedo: false })]);
const ydoc = prosemirrorJSONToYDoc(schema, { type: "doc", content: blocks(count) }, "default");
const bytes = Y.encodeStateAsUpdate(ydoc).length;

const provider = new WebsocketProvider("ws://127.0.0.1:58100/ws/doc", name, ydoc, { disableBc: true });
await new Promise((resolve) => {
  provider.messageHandlers[100] = (_encoder, decoder) => {
    decoding.readVarUint(decoder);
    resolve();
  };
});
console.log(`${name}: ${count} blocks, ${(bytes / 1e6).toFixed(2)} MB of Yjs state`);
process.exit(0);
