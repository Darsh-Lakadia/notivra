// What the browser's main thread does per key press, including native work that a JavaScript
// profile leaves out. Usage: node trace.mjs NAME [query, for example "skip=1&local=1"]
import { chromium } from "playwright";

const KEYS = 40;
const browser = await chromium.launch();
const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
await page.goto(`http://localhost:58200/?doc=${process.argv[2]}&${process.argv[3] ?? "skip=1"}`);
await page.waitForFunction(() => window.spike?.syncedAt && window.spike.editor, null, { timeout: 120_000 });
await page.evaluate(() => {
  const { editor } = window.spike;
  if (!editor) return;
  const middle = editor.state.doc.resolve(Math.floor(editor.state.doc.content.size / 2));
  editor.chain().focus().setTextSelection(middle.pos).scrollIntoView().run();
});
await page.waitForTimeout(1500);
const type = async () => {
  for (let i = 0; i < KEYS; i++) {
    await page.keyboard.press("a");
    await page.waitForTimeout(70);
  }
};
await type();

const cdp = await browser.newBrowserCDPSession();
const events = [];
cdp.on("Tracing.dataCollected", ({ value }) => events.push(...value));
await cdp.send("Tracing.start", {
  transferMode: "ReportEvents",
  traceConfig: {
    includedCategories: ["devtools.timeline", "blink", "blink.user_timing", "input", "toplevel", "v8", "cc",
      "disabled-by-default-devtools.timeline", "disabled-by-default-blink.debug.layout"],
  },
});
await type();
const done = new Promise((resolve) => cdp.once("Tracing.tracingComplete", resolve));
await cdp.send("Tracing.end");
await done;

const main = events.find((e) => e.name === "EventDispatch" && e.args?.data?.type === "keydown");
const thread = events.filter((e) => e.ph === "X" && e.dur && e.pid === main.pid && e.tid === main.tid)
  .sort((a, b) => a.ts - b.ts || b.dur - a.dur);
const self = new Map();
const total = new Map();
const stack = [];
const label = (e) => e.name + (e.name === "EventDispatch" ? `(${e.args.data.type})` : "");
for (const e of thread) {
  while (stack.length && stack.at(-1).ts + stack.at(-1).dur <= e.ts) stack.pop();
  const name = label(e);
  if (stack.length) self.set(label(stack.at(-1)), self.get(label(stack.at(-1))) - e.dur);
  self.set(name, (self.get(name) ?? 0) + e.dur);
  if (!stack.some((p) => label(p) === name)) total.set(name, (total.get(name) ?? 0) + e.dur);
  stack.push(e);
}
for (const [title, map] of [["total", total], ["self", self]]) {
  console.log(`-- ${title}, ms per key`);
  [...map].sort((a, b) => b[1] - a[1]).slice(0, 18)
    .forEach(([name, us]) => console.log(`  ${(us / 1000 / KEYS).toFixed(1).padStart(6)}  ${name}`));
}
await browser.close();
