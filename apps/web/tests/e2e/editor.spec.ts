import { type BrowserContext, expect, type Page, test } from "@playwright/test";

import { signUp } from "./helpers";

const titleOf = (page: Page) => page.getByRole("textbox", { name: "Title" });
const contentOf = (page: Page) => page.getByRole("textbox", { name: "Page content" });
const statusOf = (page: Page) => page.locator("[role=status][data-status]");

async function expectSaved(page: Page) {
  await expect(statusOf(page)).toHaveAttribute("data-status", "saved");
}

/** A new page with the cursor in its content. */
async function openNewPage(page: Page, title: string) {
  await page.getByRole("button", { name: "New page" }).first().click();
  await expect(titleOf(page)).toHaveValue("");
  await expect(titleOf(page)).toBeFocused();
  await page.keyboard.type(title);
  await page.keyboard.press("Enter");
  await expect(contentOf(page)).toBeFocused();
}

/** The same person in a second window, which shares the session but not the local copies. */
async function openSecondWindow(page: Page, context: BrowserContext): Promise<Page> {
  const other = await context.browser()!.newContext({
    storageState: await context.storageState({ indexedDB: false }),
  });
  const window = await other.newPage();
  await window.goto(page.url());
  await expect(contentOf(window)).toBeVisible();
  return window;
}

test("write with the menu, the toolbar and Markdown", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Trip");
  const content = contentOf(page);

  await page.keyboard.type("/head");
  await page.getByRole("option", { name: "Heading 2" }).click();
  await page.keyboard.type("Packing");
  await page.keyboard.press("Enter");
  await page.keyboard.type("[ ] Passport");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  await page.keyboard.type("> Book early");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Enter");
  await page.keyboard.type("/toggle");
  await expect(page.getByRole("option", { name: "Toggle" })).toBeVisible();
  await page.keyboard.press("Enter");
  await page.keyboard.type("Details");

  await content.getByText("Book early").dblclick();
  const toolbar = page.getByRole("toolbar", { name: "Formatting" });
  await toolbar.getByRole("button", { name: "Bold" }).click();
  await toolbar.getByRole("button", { name: "Color" }).click();
  await page.getByRole("menuitem", { name: "Blue", exact: true }).click();
  await toolbar.getByRole("button", { name: "Link" }).click();
  await page.getByLabel("Address").fill("example.com");
  await page.keyboard.press("Enter");
  await content.getByRole("checkbox").check();
  await expectSaved(page);

  await page.reload();
  await expect(content.getByRole("heading", { name: "Packing", level: 2 })).toBeVisible();
  await expect(content.getByRole("checkbox")).toBeChecked();
  await expect(content.getByRole("link")).toHaveAttribute("href", "https://example.com");
  await expect(content.locator("blockquote strong")).toBeVisible();
  await expect(content.locator("blockquote [data-color=blue]")).toBeVisible();
  await content.getByRole("button", { name: "Open toggle" }).click();
  await expect(content.getByRole("button", { name: "Close toggle" })).toBeVisible();
});

test("pasted Markdown becomes blocks, and undo takes it back", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Notes");
  const content = contentOf(page);
  await page.keyboard.type("Before");
  await page.keyboard.press("Enter");
  // Typing and pasting are separate steps for undo.
  await page.waitForTimeout(700);
  await content.evaluate((element) => {
    const data = new DataTransfer();
    data.setData("text/plain", "# Plan\n\n- one\n- two\n\n| a | b |\n| - | - |\n| 1 | 2 |");
    element.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true }));
  });

  await expect(content.getByRole("heading", { name: "Plan" })).toBeVisible();
  await expect(content.getByRole("listitem")).toHaveText(["one", "two"]);
  await expect(content.getByRole("cell", { name: "2" })).toBeVisible();
  await page.keyboard.press("ControlOrMeta+z");
  await expect(content).toHaveText("Before");
});

test("change blocks with the handle and the keyboard", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Blocks");
  const content = contentOf(page);
  const texts = () => content.locator("p, h1").allTextContents();
  for (const text of ["one", "two", "three"]) {
    await page.keyboard.type(text);
    if (text !== "three") await page.keyboard.press("Enter");
  }

  await page.keyboard.press("ControlOrMeta+Shift+ArrowUp");
  expect(await texts()).toEqual(["one", "three", "two"]);
  await page.keyboard.press("ControlOrMeta+d");
  expect(await texts()).toEqual(["one", "three", "three", "two"]);

  await content.getByText("two").hover();
  await page.getByRole("button", { name: "Block actions" }).click();
  await page.getByRole("menuitem", { name: "Turn into" }).click();
  await page.getByRole("menuitem", { name: "Heading 1" }).click();
  await expect(content.getByRole("heading", { name: "two" })).toBeVisible();

  await content.getByText("one").hover();
  const handle = page.getByRole("button", { name: "Block actions" });
  await expect(handle).toBeVisible();
  const from = (await handle.boundingBox())!;
  const to = (await content.getByText("two").boundingBox())!;
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + 40, to.y + to.height / 2, { steps: 10 });
  await page.mouse.move(to.x + 40, to.y + to.height - 2, { steps: 5 });
  await page.mouse.up();
  await expect(async () =>
    expect(await texts()).toEqual(["three", "three", "two", "one"]),
  ).toPass();

  await content.getByText("two").hover();
  await page.getByRole("button", { name: "Block actions" }).click();
  await page.getByRole("menuitem", { name: "Delete" }).click();
  await expect(async () => expect(await texts()).toEqual(["three", "three", "one"])).toPass();
  await expectSaved(page);
});

test("mention a person and link pages", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Restaurants");
  await page.keyboard.type("Good places");
  await expectSaved(page);
  await openNewPage(page, "Trip");
  const content = contentOf(page);
  await page.keyboard.type("Ask @ada");
  await page.getByRole("option", { name: /^Ada/ }).click();
  await page.keyboard.type("about @rest");
  await page.getByRole("option", { name: "Restaurants" }).click();
  await expect(content).toContainText("Ask @Ada about Restaurants");
  await content.getByRole("link", { name: "Restaurants" }).click();
  await expect(titleOf(page)).toHaveValue("Restaurants");
  await titleOf(page).fill("Where to eat");
  await page.goBack();
  await expect(content.getByRole("link", { name: "Where to eat" })).toBeVisible();
});

test("two windows write at the same time", async ({ page, context, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Together");
  await page.keyboard.type("First line");
  await page.keyboard.press("Enter");
  await page.keyboard.type("Last line");
  await expectSaved(page);
  const other = await openSecondWindow(page, context);

  await other.getByText("First line").click();
  await other.keyboard.press("End");
  await Promise.all([
    other.keyboard.type(" from the second window", { delay: 15 }),
    page.keyboard.type(" from the first window", { delay: 15 }),
    other.waitForTimeout(0),
  ]);
  for (const window of [page, other]) {
    await expect(contentOf(window).locator("p")).toHaveText([
      "First line from the second window",
      "Last line from the first window",
    ]);
  }
  await titleOf(other).fill("Together again");
  await expect(titleOf(page)).toHaveValue("Together again");
  await expect(page).toHaveTitle(/Together again/);
  await other.context().close();
});

// NFR-PERF-04: an edit is visible to others in under 300 ms. The second window has a browser of
// its own, so every edit goes through the server. Fails at four times the target, as CI machines
// are shared; the median is attached to the report.
test("an edit reaches another window quickly", async ({ page, context, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Quick");
  await page.keyboard.type("Start");
  await expectSaved(page);
  const other = await openSecondWindow(page, context);
  await expect(contentOf(other)).toContainText("Start");

  const delays: number[] = [];
  for (let index = 0; index < 15; index += 1) {
    const word = ` w${index}`;
    const seen = other.waitForFunction(
      (text) => document.querySelector('[aria-label="Page content"]')?.textContent?.includes(text),
      word,
      { polling: "raf" },
    );
    const start = Date.now();
    await page.keyboard.type(word);
    await seen;
    // The first edits also open the connection's buffers and compile code.
    if (index >= 5) delays.push(Date.now() - start);
  }
  delays.sort((a, b) => a - b);
  const median = delays[Math.floor(delays.length / 2)]!;
  test.info().annotations.push({
    type: "median time until another window shows an edit",
    description: `${median} ms (target 300 ms)`,
  });
  expect(median).toBeLessThan(4 * 300);
  await other.context().close();
});

test("keep writing without a connection", async ({ page, context, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Train");
  await page.keyboard.type("Online. ");
  await expectSaved(page);
  const url = page.url();

  // Before: Chromium slows down all windows while one of them is offline.
  const other = await openSecondWindow(page, context);
  await context.setOffline(true);
  await expect(statusOf(page)).toHaveText("Offline");
  await page.keyboard.type("In the tunnel.");
  await expect(contentOf(other)).toHaveText("Online.");
  await other.getByText("Online.").click({ position: { x: 1, y: 8 } });
  await other.keyboard.type("Meanwhile. ");
  await expectSaved(other);

  await context.setOffline(false);
  await expectSaved(page);
  for (const window of [page, other]) {
    await expect(contentOf(window)).toHaveText("Meanwhile. Online. In the tunnel.");
  }

  // Another page is open when the connection comes back.
  await page.getByRole("button", { name: "New page" }).first().click();
  await expect(titleOf(page)).toHaveValue("");
  await page.goBack();
  await expect(contentOf(page)).toContainText("In the tunnel.");
  await context.setOffline(true);
  await contentOf(page).click();
  await page.keyboard.press("End");
  await page.keyboard.type(" Out again.");
  await page.goForward();
  await expect(titleOf(page)).toHaveValue("");
  await context.setOffline(false);
  await expect(contentOf(other)).toContainText("Out again.");
  expect(page.url()).not.toBe(url);
  await other.context().close();
});

test("rescue changes to a page that is gone", async ({ page, context, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Draft");
  await page.keyboard.type("Saved. ");
  await expectSaved(page);
  const pageId = page.url().split("/").at(-1)!;
  const other = await openSecondWindow(page, context);

  await context.setOffline(true);
  await page.keyboard.type("Only here.");
  await other.evaluate(async (id) => {
    const token = /csrf=([^;]+)/.exec(document.cookie)?.[1] ?? "";
    for (const path of [id, `${id}/permanent`]) {
      const response = await fetch(`/api/v1/pages/${path}`, {
        method: "DELETE",
        headers: { "X-CSRF-Token": token },
      });
      if (!response.ok) throw new Error(await response.text());
    }
  }, pageId);
  await expect(other.getByRole("alert").filter({ hasText: "The page is gone" })).toBeVisible();
  await context.setOffline(false);

  await expect(page.getByText("Your last changes are only on this device.")).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download" }).click();
  expect((await download).suggestedFilename()).toBe("Draft.md");
  await page.getByRole("button", { name: "Copy to a new page" }).click();
  await expect(page).not.toHaveURL(new RegExp(pageId));
  await expect(titleOf(page)).toHaveValue("Draft");
  await expect(contentOf(page)).toHaveText("Saved. Only here.");
  await expectSaved(page);
  await page.reload();
  await expect(contentOf(page)).toHaveText("Saved. Only here.");
  await other.context().close();
});
