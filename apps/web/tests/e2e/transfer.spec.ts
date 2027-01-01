import { readFile } from "node:fs/promises";

import { expect, type Page, test } from "@playwright/test";

import { signUp } from "./helpers";

const titleOf = (page: Page) => page.getByRole("textbox", { name: "Title" });
const contentOf = (page: Page) => page.getByRole("textbox", { name: "Page content" });

// The worker makes the files, which can take a while on a busy machine.
const JOB_TIMEOUT = 60_000;

test("a page exports to Markdown", async ({ page, request }) => {
  await signUp(page, request);
  await page.getByRole("button", { name: "New page" }).first().click();
  await expect(titleOf(page)).toBeEditable();
  await page.keyboard.type("Recipes");
  await page.keyboard.press("Enter");
  await expect(contentOf(page)).toBeFocused();
  await page.keyboard.type("Flour and water");
  await expect(page.locator("[role=status][data-status]")).toHaveAttribute("data-status", "saved");

  await page.getByRole("button", { name: "Actions for Recipes" }).last().click();
  await page.getByRole("menuitem", { name: "Export…" }).click();
  const dialog = page.getByRole("dialog", { name: "Export Recipes" });
  await dialog.getByRole("combobox", { name: "Format" }).click();
  await page.getByRole("option", { name: "Markdown" }).click();
  await dialog.getByRole("button", { name: "Export" }).click();

  const download = dialog.getByRole("link", { name: "Download" });
  await expect(download).toBeVisible({ timeout: JOB_TIMEOUT });
  const file = page.waitForEvent("download");
  await download.click();
  const saved = await (await file).path();
  expect((await file).suggestedFilename()).toBe("Recipes.md");
  expect(await readFile(saved, "utf8")).toBe("# Recipes\n\nFlour and water\n");
});

test("a Markdown file becomes a page", async ({ page, request }) => {
  await signUp(page, request);
  const sidebar = page.getByRole("complementary", { name: "Sidebar" });

  const chooser = page.waitForEvent("filechooser");
  await sidebar.getByRole("button", { name: "Import" }).click();
  await (
    await chooser
  ).setFiles({
    name: "shopping.md",
    mimeType: "text/markdown",
    buffer: Buffer.from("# Shopping\n\n- [ ] Milk\n- [x] Bread\n"),
  });

  await expect(titleOf(page)).toHaveValue("Shopping", { timeout: JOB_TIMEOUT });
  await expect(contentOf(page).getByRole("checkbox")).toHaveCount(2);
  await expect(contentOf(page)).toContainText("Milk");
  await expect(page.getByText("Imported", { exact: true })).toBeVisible();
  await expect(sidebar.getByRole("link", { name: "Shopping" })).toBeVisible();
});
