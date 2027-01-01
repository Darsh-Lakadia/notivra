import { expect, type Page, test } from "@playwright/test";

import { signUp } from "./helpers";

const contentOf = (page: Page) => page.getByRole("textbox", { name: "Page content" });

async function openNewPage(page: Page, title: string) {
  await page.getByRole("button", { name: "New page" }).first().click();
  const titleBox = page.getByRole("textbox", { name: "Title" });
  await expect(titleBox).toHaveValue("");
  // Until the page is loaded, the title cannot be typed in.
  await expect(titleBox).toBeEditable();
  await expect(titleBox).toBeFocused();
  await page.keyboard.type(title);
  await page.keyboard.press("Enter");
  await expect(contentOf(page)).toBeFocused();
}

/** Pastes HTML into the editor, as copying from another page would. */
async function paste(page: Page, html: string) {
  await contentOf(page).evaluate((element, html) => {
    const data = new DataTransfer();
    data.setData("text/html", html);
    element.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true }));
  }, html);
}

test("an earlier version comes back", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Essay");
  await page.keyboard.type("The first draft");
  await expect(page.locator("[role=status][data-status]")).toHaveAttribute("data-status", "saved");

  await page.getByRole("button", { name: "Page history" }).click();
  const history = page.getByRole("dialog", { name: "Page history" });
  await history.getByRole("textbox", { name: "Version name" }).fill("First draft");
  await history.getByRole("button", { name: "Save", exact: true }).click();
  await expect(history.getByRole("button", { name: /First draft/ })).toBeVisible();
  await page.keyboard.press("Escape");

  await contentOf(page).click();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("Something else entirely");
  await expect(page.locator("[role=status][data-status]")).toHaveAttribute("data-status", "saved");

  await page.getByRole("button", { name: "Page history" }).click();
  await history.getByRole("button", { name: /First draft/ }).click();
  await expect(history.getByRole("textbox", { name: "Version content" })).toHaveText(
    "The first draft",
  );
  await history.getByRole("button", { name: "Restore this version" }).click();

  await expect(history).toBeHidden();
  await expect(contentOf(page)).toHaveText("The first draft");
  await page.reload();
  await expect(contentOf(page)).toHaveText("The first draft");
});

// NFR-PERF-03: median under 16 ms at 2,000 blocks and under 50 ms at 5,000 on a mid-range laptop.
// CI runs the development build on shared machines, so a test fails only at four times the
// target. The measured medians are attached to the report, to follow the trend.
for (const [blocks, target] of [
  [2000, 16],
  [5000, 50],
  [20000, 150],
] as const) {
  test(`typing on a page with ${blocks} blocks`, async ({ page, request }) => {
    test.slow();
    await signUp(page, request);
    await openNewPage(page, "Long");
    const lines = Array.from(
      { length: blocks },
      (_, index) => `<p>Line ${index + 1} with some words that make it a sentence.</p>`,
    );
    await paste(page, lines.join(""));
    const middle = contentOf(page)
      .locator("p")
      .nth(blocks / 2);
    await expect(contentOf(page)).toHaveAttribute("data-long", "true");
    await expect(contentOf(page).locator("p").last()).toContainText(`Line ${blocks}`);

    // The time from a key press until the next frame is drawn, over 40 real key presses.
    await middle.click();
    // The first key presses also load and compile code. They are not measured.
    for (let index = 0; index < 10; index += 1) await page.keyboard.press("y");
    await contentOf(page).evaluate((element) => {
      const delays: number[] = [];
      Object.assign(window, { keyDelays: delays });
      element.addEventListener("keydown", (event) => {
        const start = event.timeStamp;
        requestAnimationFrame(() => setTimeout(() => delays.push(performance.now() - start)));
      });
    });
    for (let index = 0; index < 40; index += 1) await page.keyboard.press("x");
    await expect(middle).toContainText("x".repeat(40));
    const delays = await page.evaluate(() =>
      [...(window as unknown as { keyDelays: number[] }).keyDelays].sort((a, b) => a - b),
    );
    const median = delays[Math.floor(delays.length / 2)]!;
    test.info().annotations.push({
      type: `median key delay at ${blocks} blocks`,
      description: `${median.toFixed(1)} ms (target ${target} ms)`,
    });
    // Shared CI machines take 60 to 75 ms for a frame however small the page is, so the check
    // only catches pages that get much slower. The target is in the report above.
    expect(median).toBeLessThan(Math.max(target * 4, 100));
  });
}
