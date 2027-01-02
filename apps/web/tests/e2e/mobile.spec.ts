import { expect, type Page, test } from "@playwright/test";

import { signUp } from "./helpers";

/** Nothing sticks out at the side, which would let the whole page move sideways. */
async function expectNoSidewaysScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

test("the app works on a phone", async ({ page, request }) => {
  await page.goto("/");
  await expectNoSidewaysScroll(page);

  await signUp(page, request);
  await expectNoSidewaysScroll(page);

  await page.getByRole("button", { name: "Open sidebar" }).click();
  const sidebar = page.getByRole("dialog", { name: "Sidebar" });
  await sidebar.getByRole("button", { name: "New page" }).click();
  await expect(sidebar).toBeHidden();
  const title = page.getByRole("textbox", { name: "Title" });
  await expect(title).toBeEditable();
  await page.keyboard.type("Groceries");
  await page.keyboard.press("Enter");
  await page.keyboard.type("Milk and bread");
  await expect(page.getByRole("textbox", { name: "Page content" })).toContainText("Milk");
  await expectNoSidewaysScroll(page);

  await page.getByRole("button", { name: "Open sidebar" }).click();
  await expect(sidebar.getByRole("link", { name: "Groceries" })).toBeVisible();
});
