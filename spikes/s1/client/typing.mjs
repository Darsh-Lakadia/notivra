// Criterion 4: how long documents load, and how fast typing in them is.
// Usage: node typing.mjs NAME BLOCKS [cpu slowdown] [runs] [--floor] [--skip-only]
// Runs alternate between the variants, so that a busy machine affects them alike.
import { chromium } from "playwright";

const [doc, blocks, slowdown] = [process.argv[2], process.argv[3], Number(process.argv[4] ?? 1)];
const KEYS = 120;

const percentile = (values, share) =>
  [...values].sort((a, b) => a - b)[Math.min(values.length - 1, Math.floor(values.length * share))];
const round = (value) => Math.round(value * 10) / 10;

async function open(browser, { skip, local }) {
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: slowdown });
  await page.goto(`http://127.0.0.1:${process.env.PORT ?? 58200}/?doc=${doc}&skip=${skip ? 1 : 0}&local=${local ? 1 : 0}`);
  await page.waitForFunction(() => window.spike?.syncedAt && window.spike.editor, null, { timeout: 300_000 });
  // Synchronized, rendered, laid out and painted.
  const loaded = await page.evaluate(
    () =>
      new Promise((resolve) => {
        requestAnimationFrame(() => setTimeout(() => resolve(performance.now())));
      }),
  );
  return { page, cdp, loaded };
}

async function typeInto(page) {
  await page.evaluate(() => {
    const { editor } = window.spike;
    const middle = editor.state.doc.resolve(Math.floor(editor.state.doc.content.size / 2));
    editor.chain().focus().setTextSelection(middle.pos).scrollIntoView().run();
    window.samples = { work: [], paint: [] };
    const channel = new MessageChannel();
    let started;
    const queue = [];
    channel.port1.onmessage = () => queue.shift()();
    const afterTask = (callback) => {
      queue.push(callback);
      channel.port2.postMessage(0);
    };
    document.addEventListener(
      "keydown",
      () => {
        started = performance.now();
        const start = started;
        // Work: everything the key press ran on the main thread, up to the next task.
        afterTask(() => window.samples.work.push(performance.now() - start));
        // Paint: until the frame that shows the character is done.
        requestAnimationFrame(() =>
          afterTask(() => window.samples.paint.push(performance.now() - start)),
        );
      },
      { capture: true },
    );
  });
  await page.waitForTimeout(1500);
  for (let i = 0; i < KEYS; i++) {
    await page.keyboard.press("abcdefgh"[i % 8]);
    await page.waitForTimeout(70);
  }
  const samples = await page.evaluate(() => window.samples);
  const stats = (values) => {
    const kept = values.slice(10); // The first keys warm up the JIT compiler.
    return `median ${round(percentile(kept, 0.5))}  p95 ${round(percentile(kept, 0.95))}`;
  };
  return `main-thread work: ${stats(samples.work)} ms | key to paint: ${stats(samples.paint)} ms`;
}

const VARIANTS = {
  ...(!process.argv.includes("--skip-only") && { "collaborative": { skip: false, local: false } }),
  "collaborative, skip off-screen": { skip: true, local: false },
  ...(process.argv.includes("--floor") && {
    "no collaboration, skip off-screen": { skip: true, local: true },
  }),
};
const runs = Number(process.argv[5] ?? 1);
const browser = await chromium.launch({ args: ["--enable-precise-memory-info"] });
for (let run = 1; run <= runs; run++) {
  for (const [name, variant] of Object.entries(VARIANTS)) {
    const { page, loaded } = await open(browser, variant);
    const heap = await page.evaluate(() => performance.memory.usedJSHeapSize / 1e6);
    console.log(
      `${blocks} blocks, cpu/${slowdown}, run ${run}, ${name}: ` +
        `loaded in ${Math.round(loaded)} ms, ${Math.round(heap)} MB heap\n  ${await typeInto(page)}`,
    );
    await page.context().close();
  }
}
await browser.close();
