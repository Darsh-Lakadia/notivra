import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

import { openSettings, signUp } from "./helpers";

// WCAG 2.2 level AA, and the levels below it.
const RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/** The problems axe finds on the page as it is now, in a form that is easy to read in a failure. */
async function problems(page: Page, include?: string) {
  let builder = new AxeBuilder({ page }).withTags(RULES);
  if (include) builder = builder.include(include);
  const { violations } = await builder.analyze();
  return violations.map((violation) => ({
    rule: violation.id,
    impact: violation.impact,
    where: violation.nodes.map((node) => node.target.join(" ")).slice(0, 5),
  }));
}

test("the pages before signing in", async ({ page }) => {
  for (const path of ["/", "/login", "/register", "/forgot-password"]) {
    await page.goto(path);
    await expect(page.getByRole("main")).toBeVisible();
    expect(await problems(page), path).toEqual([]);
  }
});

test("the workspace, a page and its dialogs", async ({ page, request }) => {
  await signUp(page, request);
  expect(await problems(page), "home").toEqual([]);

  await page.getByRole("button", { name: "New page" }).first().click();
  const title = page.getByRole("textbox", { name: "Title" });
  await expect(title).toBeEditable();
  await page.keyboard.type("Plans");
  await page.keyboard.press("Enter");
  await page.keyboard.type("# Goals\nShip it\n[] Write the docs");
  await expect(page.getByRole("checkbox")).toHaveCount(1);
  expect(await problems(page), "page").toEqual([]);

  await page.getByRole("button", { name: "Share" }).click();
  await expect(
    page.getByRole("dialog", { name: "Share" }).getByRole("button", { name: "Create a link" }),
  ).toBeVisible();
  expect(await problems(page, "[role=dialog]"), "share").toEqual([]);
  await page.keyboard.press("Escape");

  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByRole("dialog")).toBeVisible();
  expect(await problems(page, "[role=dialog]"), "search").toEqual([]);
  await page.keyboard.press("Escape");

  const settings = await openSettings(page, "Preferences");
  await expect(settings).toBeVisible();
  expect(await problems(page, "[role=dialog]"), "settings").toEqual([]);
});

test("dark mode", async ({ page, request }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await signUp(page, request);
  expect(await problems(page), "home").toEqual([]);
});
