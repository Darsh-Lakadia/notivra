import { expect, type Page, test } from "@playwright/test";

import { signUp } from "./helpers";

const grid = (page: Page) => page.getByRole("grid").first();
const cellOf = (page: Page, property: string) =>
  grid(page).getByRole("button", { name: `${property}: change` });

/** A database at the top of the workspace, open in its table. */
async function newDatabase(page: Page, title: string) {
  await expect(async () => {
    await page.getByRole("button", { name: "New database" }).click({ timeout: 1000 });
    await expect(page.getByRole("textbox", { name: "Title" })).toBeVisible({ timeout: 3000 });
  }).toPass({ timeout: 20_000 });
  await expect(grid(page)).toBeVisible();
  await page.getByRole("textbox", { name: "Title" }).fill(title);
}

async function addRow(page: Page, title: string) {
  const rows = grid(page).getByRole("row");
  const before = await rows.count();
  await page.getByRole("button", { name: "New", exact: true }).last().click();
  await expect(rows).toHaveCount(before + 1);
  await cellOf(page, "Name").last().click();
  await page.keyboard.type(title);
  await page.keyboard.press("Enter");
  await expect(grid(page)).toContainText(title);
}

test("a table with rows, a select property, a filter and a sort", async ({ page, request }) => {
  await signUp(page, request);
  await newDatabase(page, "Tasks");
  await expect(grid(page).getByRole("columnheader")).toHaveText(["Name", "Tags"]);

  await page.getByRole("button", { name: "Add a property" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name", { exact: true }).fill("Points");
  await dialog.getByRole("combobox", { name: "Type" }).click();
  await page.getByRole("option", { name: "Number" }).click();
  await dialog.getByRole("button", { name: "Add property" }).click();
  await expect(dialog).toBeHidden();
  await expect(grid(page).getByRole("columnheader")).toHaveText(["Name", "Tags", "Points"]);

  for (const [title, points] of [
    ["Write the plan", "3"],
    ["Book the venue", "1"],
    ["Send invitations", "2"],
  ] as const) {
    await addRow(page, title);
    await cellOf(page, "Points").last().click();
    await page.keyboard.type(points);
    await page.keyboard.press("Enter");
  }

  // A new option, made while choosing it.
  await cellOf(page, "Tags").first().click();
  await page.keyboard.type("Urgent");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Escape");
  await expect(grid(page)).toContainText("Urgent");

  await page.getByRole("button", { name: "Sort" }).click();
  await page.getByRole("combobox", { name: "Add a sort" }).click();
  await page.getByRole("option", { name: "Points" }).click();
  await page.keyboard.press("Escape");
  const titles = grid(page).getByRole("row").locator("[aria-label='Name: change']");
  await expect(titles).toHaveText([/Book the venue/, /Send invitations/, /Write the plan/]);

  // The sidebar has a search button too.
  await page.getByRole("main").getByRole("button", { name: "Search" }).click();
  await page.keyboard.type("venue");
  await expect(titles).toHaveText([/Book the venue/]);

  await page.reload();
  await expect(titles).toHaveCount(3);
  await expect(titles.first()).toContainText("Book the venue");
});

test("a board, and moving a card to another column", async ({ page, request }) => {
  await signUp(page, request);
  await newDatabase(page, "Pipeline");

  await page.getByRole("button", { name: "Add a property" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Name", { exact: true }).fill("Stage");
  await dialog.getByRole("combobox", { name: "Type" }).click();
  await page.getByRole("option", { name: "Select", exact: true }).click();
  for (const name of ["Lead", "Won"]) {
    await dialog.getByRole("button", { name: "Add an option" }).click();
    await dialog.getByRole("textbox", { name: "Option name" }).last().fill(name);
  }
  await dialog.getByRole("button", { name: "Add property" }).click();
  await expect(dialog).toBeHidden();
  await addRow(page, "Acme");

  await page.getByRole("button", { name: "Add a view" }).click();
  await page.getByRole("menuitem", { name: "Board" }).click();
  await expect(page.getByRole("tab", { name: "Board", selected: true })).toBeVisible();
  const noStage = page.getByRole("region", { name: "No Stage" });
  const won = page.getByRole("region", { name: "Won" });
  const card = page.getByRole("link", { name: "Acme" });
  await expect(noStage.getByRole("link", { name: "Acme" })).toBeVisible();

  const from = await card.boundingBox();
  const to = await won.boundingBox();
  await page.mouse.move(from!.x + 20, from!.y + 10);
  await page.mouse.down();
  await page.mouse.move(from!.x + 40, from!.y + 20, { steps: 5 });
  await page.mouse.move(to!.x + 40, to!.y + 60, { steps: 10 });
  await page.mouse.up();
  await expect(won.getByRole("link", { name: "Acme" })).toBeVisible();

  await page.reload();
  await expect(page.getByRole("tab", { name: "Board", selected: true })).toBeVisible();
  await expect(won.getByRole("link", { name: "Acme" })).toBeVisible();
});

test("a row opens as a page with its properties", async ({ page, request }) => {
  await signUp(page, request);
  await newDatabase(page, "Reading list");
  await addRow(page, "A good book");

  await grid(page).getByRole("link", { name: "Open" }).first().click();
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue("A good book");
  await expect(page.getByText("Tags")).toBeVisible();
  await page.getByRole("button", { name: "Tags: change" }).click();
  await page.keyboard.type("Fiction");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Tags: change" })).toContainText("Fiction");
  // Rows are not listed in the sidebar, only their database is.
  const tree = page.getByRole("tree", { name: "Pages" });
  await expect(tree.getByText("Reading list")).toBeVisible();
  await expect(tree.getByText("A good book")).toHaveCount(0);
});
