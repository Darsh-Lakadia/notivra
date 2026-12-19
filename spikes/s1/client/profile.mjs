// Where the time goes while typing. Usage: node profile.mjs NAME  (needs: vite build --minify false)
import { chromium } from "playwright";

const browser = await chromium.launch();
const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
await page.goto(`http://localhost:58200/?doc=${process.argv[2]}&skip=1`);
await page.waitForFunction(() => window.spike?.syncedAt);
await page.evaluate(() => {
  const { editor } = window.spike;
  const middle = editor.state.doc.resolve(Math.floor(editor.state.doc.content.size / 2));
  editor.chain().focus().setTextSelection(middle.pos).scrollIntoView().run();
});
await page.waitForTimeout(1500);
const keys = 60;
const type = async () => {
  for (let i = 0; i < keys; i++) {
    await page.keyboard.press("a");
    await page.waitForTimeout(70);
  }
};
await type();

const cdp = await page.context().newCDPSession(page);
await cdp.send("Performance.enable");
const metrics = async () =>
  Object.fromEntries((await cdp.send("Performance.getMetrics")).metrics.map((m) => [m.name, m.value]));
await cdp.send("Profiler.enable");
await cdp.send("Profiler.setSamplingInterval", { interval: 200 });
const before = await metrics();
await cdp.send("Profiler.start");
await type();
const { profile } = await cdp.send("Profiler.stop");
const after = await metrics();

for (const name of ["ScriptDuration", "LayoutDuration", "RecalcStyleDuration", "TaskDuration"]) {
  console.log(`${name.padEnd(22)} ${(((after[name] - before[name]) * 1000) / keys).toFixed(1)} ms per key`);
}
const nodes = new Map(profile.nodes.map((node) => [node.id, { ...node, self: 0 }]));
profile.samples.forEach((id, i) => (nodes.get(id).self += profile.timeDeltas[i] / 1000));
const inclusive = new Map();
const own = new Map();
function walk(id, seen) {
  const node = nodes.get(id);
  const name = `${node.callFrame.functionName || "(anonymous)"}:${node.callFrame.lineNumber}`;
  const first = !seen.has(name);
  let total = node.self;
  for (const child of node.children ?? []) total += walk(child, new Set(seen).add(name));
  if (first) inclusive.set(name, (inclusive.get(name) ?? 0) + total);
  own.set(name, (own.get(name) ?? 0) + node.self);
  return total;
}
walk(profile.nodes[0].id, new Set());
for (const [title, map] of [["inclusive", inclusive], ["self", own]]) {
  console.log(`-- ${title}, ms per key`);
  [...map].filter(([name]) => !/^\((root|program|idle)/.test(name)).sort((a, b) => b[1] - a[1]).slice(0, 28)
    .forEach(([name, ms]) => console.log(`  ${(ms / keys).toFixed(1).padStart(6)}  ${name}`));
}
await browser.close();
