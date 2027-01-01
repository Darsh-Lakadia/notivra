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

const saved = (page: Page) =>
  expect(page.locator("[role=status][data-status]")).toHaveAttribute("data-status", "saved");

test("the search box finds titles, forgives typos and opens the page", async ({
  page,
  request,
}) => {
  await signUp(page, request);
  await openNewPage(page, "Quarterly planning");
  await saved(page);
  await page.getByRole("link", { name: "Home" }).click();

  await page.keyboard.press("ControlOrMeta+k");
  const palette = page.getByRole("dialog", { name: "Search" });
  await expect(palette.getByText("Quarterly planning")).toBeVisible();
  // One letter missing. Further from the title than that is not a typo any more.
  await palette.getByRole("combobox").fill("quartely");
  const found = palette.getByRole("option", { name: /Quarterly planning/ });
  await expect(found).toBeVisible();
  await page.keyboard.press("Enter");

  await expect(palette).toBeHidden();
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue("Quarterly planning");
});

test("words in a page are found, with filters on the results page", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Notes");
  await page.keyboard.type("The marmalade recipe needs bitter oranges");
  await saved(page);

  const palette = page.getByRole("dialog", { name: "Search" });
  // The words are indexed a moment after they are written. Each try searches again.
  await expect(async () => {
    if (await palette.isVisible()) await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Search" }).first().click();
    await palette.getByRole("combobox").fill("marmalade oranges");
    await expect(palette.locator("mark").first()).toHaveText("marmalade", { timeout: 3000 });
  }).toPass({ timeout: 45_000 });

  await palette.getByRole("option", { name: /See all results/ }).click();
  const results = page.getByRole("region", { name: "Results" });
  await expect(results.getByRole("link", { name: /Notes/ })).toBeVisible();
  await expect(results.locator("mark")).toHaveText(["marmalade", "oranges"]);

  await page.getByRole("combobox", { name: "Type" }).click();
  await page.getByRole("option", { name: "Databases", exact: true }).click();
  await expect(page).toHaveURL(/type=database/);
  await expect(results.getByRole("status")).toHaveText(/Nothing matches/);
});

test("a page shows which pages link to it", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Target");
  await saved(page);
  const target = page.url();
  await openNewPage(page, "Source");
  await page.keyboard.type("See @Targ");
  await page.getByRole("option", { name: "Target" }).click();
  await saved(page);

  await page.goto(target);
  await expect(async () => {
    await page.reload();
    await expect(page.getByRole("button", { name: "1 backlink" })).toBeVisible({ timeout: 3000 });
  }).toPass({ timeout: 45_000 });
  await page.getByRole("button", { name: "1 backlink" }).click();
  await expect(page.getByRole("list", { name: "Linked from" })).toContainText("Source");
});
