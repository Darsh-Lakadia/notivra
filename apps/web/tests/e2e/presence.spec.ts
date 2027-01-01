import { expect, type Page, test } from "@playwright/test";

import { withColleague } from "./helpers";

const contentOf = (page: Page) => page.getByRole("textbox", { name: "Page content" });
const row = (page: Page, name: string) =>
  page.getByRole("tree", { name: "Pages" }).getByRole("treeitem", { name, exact: true });

const saved = (page: Page) =>
  expect(page.locator("[role=status][data-status]")).toHaveAttribute("data-status", "saved");

test("people see who else is on a page, where they write, and the pages others make", async ({
  page,
  browser,
  request,
}) => {
  const bob = await withColleague(page, browser, request);

  await page.getByRole("button", { name: "New page" }).first().click();
  await page.getByRole("textbox", { name: "Title" }).fill("Roadmap");
  await contentOf(page).click();
  await page.keyboard.type("Goals for the spring.");
  await saved(page);

  // Bob's sidebar has the page, and its title, without loading again.
  await expect(row(bob, "Roadmap")).toBeVisible({ timeout: 15_000 });
  await row(bob, "Roadmap").click();
  await expect(contentOf(bob)).toContainText("Goals for the spring.");

  await expect(page.getByRole("group", { name: "Also here: Bob" })).toBeVisible();
  await expect(bob.getByRole("group", { name: "Also here: Ada" })).toBeVisible();

  await contentOf(bob).click();
  await bob.keyboard.press("End");
  await bob.keyboard.type(" And summer.");
  await expect(contentOf(page)).toContainText("Goals for the spring. And summer.");
  await expect(page.locator(".ProseMirror-yjs-cursor", { hasText: "Bob" })).toBeVisible();

  // Leaving the page is seen at once.
  await bob.getByRole("link", { name: "Home" }).click();
  await expect(page.getByRole("group", { name: "Also here: Bob" })).toBeHidden();
  await expect(page.locator(".ProseMirror-yjs-cursor")).toHaveCount(0);

  // So is a page that is renamed.
  await page.getByRole("textbox", { name: "Title" }).fill("Roadmap 2027");
  await expect(row(bob, "Roadmap 2027")).toBeVisible({ timeout: 15_000 });
});
