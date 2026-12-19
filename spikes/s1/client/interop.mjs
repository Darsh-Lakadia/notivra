// Criterion 1: stock TipTap and y-websocket work with the Python gateway.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";

import { chromium } from "playwright";

const doc = `interop-${Date.now()}`;
const browser = await chromium.launch();

async function open(name) {
  const page = await (await browser.newContext()).newPage();
  page.on("pageerror", (error) => assert.fail(`${name}: ${error}`));
  await page.goto(`http://localhost:58200/?doc=${doc}&name=${name}`);
  await page.waitForFunction(() => window.spike?.syncedAt);
  return page;
}
const text = (page) => page.evaluate(() => window.spike.editor.getText());
const type = async (page, value) => {
  await page.locator(".tiptap").focus();
  await page.keyboard.type(value, { delay: 15 });
};
async function settle(...pages) {
  for (let i = 0; i < 100; i++) {
    const texts = await Promise.all(pages.map(text));
    if (texts.every((t) => t === texts[0])) return texts[0];
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  assert.fail("the editors did not converge");
}

const anna = await open("Anna");
const ben = await open("Ben");

await type(anna, "# Title");
await anna.keyboard.press("Enter");
await type(anna, "Hello from Anna.");
await ben.getByText("Hello from Anna.").waitFor();
assert.equal(await ben.locator(".tiptap h1").innerText(), "Title");
console.log("ok  sync: formatted text reaches the other editor");

await ben.locator(".collaboration-carets__label", { hasText: "Anna" }).waitFor();
console.log("ok  awareness: the other editor's cursor is visible");

await Promise.all([type(anna, "AAAAAAAAAA"), type(ben, "BBBBBBBBBB")]);
const merged = await settle(anna, ben);
assert.equal(merged.match(/A(?!nna)/g).length, 10);
assert.equal(merged.match(/B/g).length, 10);
console.log("ok  concurrent typing: both edits survive");

assert.ok((await anna.evaluate(() => window.spike.acknowledged)) > 0);
console.log("ok  acknowledgements reach the browser through a y-websocket message handler");

execFileSync("docker", ["kill", "--signal", "KILL", "s1-gateway"]);
await anna.waitForFunction(() => !window.spike.provider.wsconnected);
await type(anna, " offline-anna");
await type(ben, " offline-ben");
execFileSync("docker", ["start", "s1-gateway"]);
await anna.waitForFunction(() => window.spike.provider.synced, null, { timeout: 60_000 });
await ben.waitForFunction(() => window.spike.provider.synced, null, { timeout: 60_000 });
const recovered = await settle(anna, ben);
assert.ok(recovered.includes("offline-anna") && recovered.includes("offline-ben"), recovered);
console.log("ok  reconnect: edits made while the server was down are merged");

await anna.context().close();
await ben.locator(".collaboration-carets__label", { hasText: "Anna" }).waitFor({ state: "detached", timeout: 5_000 });
console.log("ok  presence: a closed tab disappears within 5 seconds");

const late = await open("Cleo");
assert.equal(await settle(ben, late), recovered);
console.log("ok  persistence: a new editor loads the same document");

await browser.close();
