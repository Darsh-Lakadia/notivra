import { expect, type Locator, type Page, test } from "@playwright/test";

import { signUp } from "./helpers";

const treeOf = (page: Page) => page.getByRole("tree", { name: "Pages" });
const row = (page: Page, name: string) => treeOf(page).getByRole("treeitem", { name, exact: true });

/** The visible tree, with two spaces for each level. */
async function expectTree(page: Page, lines: string[]) {
  await expect(async () => {
    const items = await treeOf(page)
      .getByRole("treeitem")
      .evaluateAll((elements) =>
        elements
          .map((element) => ({
            top: element.getBoundingClientRect().top,
            line: "  ".repeat(Number(element.ariaLevel) - 1) + element.ariaLabel,
          }))
          .sort((a, b) => a.top - b.top)
          .map(({ line }) => line),
      );
    expect(items).toEqual(lines);
  }).toPass({ timeout: 20_000 });
}

/** Add pages at the top of the open workspace without clicking through the app. */
async function addPages(page: Page, titles: string[]) {
  await page.evaluate(async (names) => {
    const workspace_id = window.location.pathname.split("/")[2];
    const token = /csrf=([^;]+)/.exec(document.cookie)?.[1] ?? "";
    for (const title of names) {
      const response = await fetch("/api/v1/pages", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify({ id: crypto.randomUUID(), workspace_id, title }),
      });
      if (!response.ok) throw new Error(await response.text());
    }
  }, titles);
  await page.reload();
  await expectTree(page, titles);
}

/** Drag to a height within the other line: 0 is its top edge and 1 its bottom edge. */
async function drag(page: Page, from: Locator, to: Locator, height: number) {
  const start = (await from.boundingBox())!;
  const end = (await to.boundingBox())!;
  await page.mouse.move(start.x + 80, start.y + start.height / 2);
  await page.mouse.down();
  await page.mouse.move(end.x + 80, end.y + end.height * height, { steps: 8 });
  await page.mouse.up();
}

const openMenu = async (page: Page, name: string) => row(page, name).click({ button: "right" });

test("write a page with a page inside", async ({ page, request }) => {
  await signUp(page, request);
  await page.getByRole("button", { name: "New page" }).first().click();
  const title = page.getByRole("textbox", { name: "Title" });
  await expect(title).toBeFocused();
  await title.fill("Plans");
  await expect(row(page, "Plans")).toBeVisible();
  await page.getByRole("button", { name: "Add icon" }).click();
  await page.getByLabel("Search emoji").fill("rocket");
  await page.getByRole("gridcell", { name: "rocket" }).click();
  await expect(row(page, "Plans")).toContainText("🚀");

  await title.press("Enter");
  await page.keyboard.type("/new page");
  await page.getByRole("option", { name: "New page inside" }).click();
  await expect(title).toHaveValue("");
  await title.fill("Summer");
  await expectTree(page, ["Plans", "  Summer"]);

  await page.reload();
  await expect(title).toHaveValue("Summer");
  await expect(page).toHaveTitle(/Summer/);
  await expectTree(page, ["Plans", "  Summer"]);
  const breadcrumbs = page.getByRole("navigation", { name: "Breadcrumbs" });
  await breadcrumbs.getByRole("link", { name: "Plans" }).click();
  await expect(title).toHaveValue("Plans");
  await expect(page.getByRole("button", { name: "Change icon" })).toHaveText("🚀");
  // The content has a link to the new page, so it is not listed again below.
  await expect(page.getByRole("main").getByRole("link", { name: "Summer" })).toHaveCount(1);
});

test("drag pages to reorder and nest them", async ({ page, request }) => {
  await signUp(page, request);
  await addPages(page, ["A", "B", "C"]);

  await drag(page, row(page, "C"), row(page, "A"), 0.1);
  await expectTree(page, ["C", "A", "B"]);
  await drag(page, row(page, "B"), row(page, "C"), 0.5);
  await expectTree(page, ["C", "  B", "A"]);
  // Right below an open page is inside it, before the first page there.
  await drag(page, row(page, "A"), row(page, "C"), 0.95);
  await expectTree(page, ["C", "  A", "  B"]);

  await page.reload();
  await expectTree(page, ["C", "  A", "  B"]);
  // Dragging did not open a page.
  await expect(page.getByRole("heading", { name: "Ada's space" })).toBeVisible();
});

test("use the tree with the keyboard only", async ({ page, request }) => {
  await signUp(page, request);
  await addPages(page, ["A", "B", "C"]);

  await treeOf(page).focus();
  await page.keyboard.press("End");
  await page.keyboard.press("Alt+Shift+ArrowUp");
  await expectTree(page, ["A", "C", "B"]);
  await page.keyboard.press("Alt+Shift+ArrowRight");
  await expectTree(page, ["A", "  C", "B"]);
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft");
  await expectTree(page, ["A", "B"]);
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue("C");
  await page.reload();
  await expectTree(page, ["A", "  C", "B"]);
  await treeOf(page).focus();
  await page.keyboard.press("Alt+Shift+ArrowLeft");
  await expectTree(page, ["A", "C", "B"]);
});

test("trash, restore, archive and delete pages", async ({ page, request }) => {
  await signUp(page, request);
  await addPages(page, ["A", "B"]);

  await openMenu(page, "A");
  await page.getByRole("menuitem", { name: "Move to trash" }).click();
  await expectTree(page, ["B"]);
  await page.getByRole("button", { name: "Undo" }).click();
  await expectTree(page, ["A", "B"]);

  await openMenu(page, "A");
  await page.getByRole("menuitem", { name: "Archive" }).click();
  await expectTree(page, ["B"]);
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await page.getByRole("link", { name: /^A/ }).click();
  await expect(page.getByText("This page is archived.")).toBeVisible();
  await page.getByRole("main").getByRole("button", { name: "Unarchive" }).click();
  await expectTree(page, ["A", "B"]);

  await page.getByRole("button", { name: "Actions for A" }).last().click();
  await page.getByRole("menuitem", { name: "Move to trash" }).click();
  await expect(page.getByText("This page is in the trash.")).toBeVisible();
  await page.getByRole("button", { name: "Trash", exact: true }).click();
  await page.getByLabel("Search the trash").fill("nothing like this");
  await expect(page.getByText("No page with this title")).toBeVisible();
  await page.getByLabel("Search the trash").fill("a");
  await page.getByRole("button", { name: "Delete A for good" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete for good" }).click();
  await expect(page.getByRole("heading", { name: "Ada's space" })).toBeVisible();
  await expectTree(page, ["B"]);
});

test("favorites, duplicates, moving and recent pages", async ({ page, request }) => {
  await signUp(page, request);
  await addPages(page, ["A", "B", "C"]);
  const favorites = page.getByRole("region", { name: "Favorites" });

  for (const name of ["A", "B"]) {
    await openMenu(page, name);
    await page.getByRole("menuitem", { name: "Add to favorites" }).click();
    await expect(favorites.getByRole("link", { name })).toBeVisible();
  }
  await drag(
    page,
    favorites.getByRole("link", { name: "B" }),
    favorites.getByRole("link", { name: "A" }),
    0.1,
  );
  await expect(favorites.getByRole("link")).toHaveText(["B", "A"]);

  await openMenu(page, "A");
  await page.getByRole("menuitem", { name: "Duplicate" }).click();
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue("A (copy)");
  await expectTree(page, ["A", "A (copy)", "B", "C"]);

  await openMenu(page, "C");
  await page.getByRole("menuitem", { name: "Move to…" }).click();
  await page.getByRole("combobox").fill("copy");
  await page.getByRole("option", { name: "A (copy)" }).click();
  await expect(page.getByRole("option")).toHaveCount(0);
  await row(page, "A (copy)").getByRole("button", { name: "Expand A (copy)" }).click();
  await expectTree(page, ["A", "A (copy)", "  C", "B"]);

  await page.getByRole("link", { name: "Home" }).click();
  const recent = page.getByRole("region", { name: "Recently opened" });
  await expect(recent.getByRole("link", { name: "A (copy)" })).toBeVisible();
  await page.reload();
  await expect(favorites.getByRole("link")).toHaveText(["B", "A"]);
});
