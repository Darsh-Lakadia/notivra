import { expect, type Page, test } from "@playwright/test";

import { signUp } from "./helpers";

const contentOf = (page: Page) => page.getByRole("textbox", { name: "Page content" });

const saved = (page: Page) =>
  expect(page.locator("[role=status][data-status]")).toHaveAttribute("data-status", "saved");

async function openNewPage(page: Page, title: string) {
  await page.getByRole("button", { name: "New page" }).first().click();
  const titleBox = page.getByRole("textbox", { name: "Title" });
  await expect(titleBox).toHaveValue("");
  // Until the page is loaded, the title cannot be typed in.
  await expect(titleBox).toBeEditable();
  await titleBox.focus();
  await page.keyboard.type(title);
  await page.keyboard.press("Enter");
  await expect(contentOf(page)).toBeFocused();
}

test("a page published with a link can be read without an account, until the link stops", async ({
  page,
  request,
  browser,
}) => {
  await signUp(page, request);
  await openNewPage(page, "Team handbook");
  await page.keyboard.type("Welcome to the team.");
  await saved(page);

  await page.getByRole("button", { name: "Share" }).click();
  const share = page.getByRole("dialog", { name: "Share" });
  await share.getByRole("button", { name: "Create a link" }).click();
  const address = await share.getByRole("textbox", { name: "The new link" }).inputValue();
  expect(address).toContain("/share/");
  await page.keyboard.press("Escape");
  await expect(share).toBeHidden();

  const visitor = await browser.newPage();
  await visitor.goto(address);
  await expect(visitor.getByRole("heading", { name: "Team handbook" })).toBeVisible();
  await expect(visitor.getByText("Welcome to the team.")).toBeVisible();
  await expect(visitor.getByRole("textbox", { name: "Page content" })).toHaveAttribute(
    "contenteditable",
    "false",
  );

  await page.getByRole("button", { name: "Share" }).click();
  await share.getByRole("button", { name: "Stop this link" }).click();
  await expect(share.getByRole("list", { name: "Links" })).toBeHidden();
  await visitor.reload();
  await expect(visitor.getByRole("heading", { name: "This page is not available" })).toBeVisible();
  await visitor.close();
});

test("restricting a page shows who keeps access", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Salaries");
  await saved(page);

  await page.getByRole("button", { name: "Share" }).click();
  const share = page.getByRole("dialog", { name: "Share" });
  await share.getByRole("switch", { name: "Only people invited" }).click();

  await expect(share.getByRole("switch", { name: "Only people invited" })).toBeChecked();
  await expect(share.getByText("Only the people invited can open it")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.reload();
  await page.getByRole("button", { name: "Share" }).click();
  await expect(share.getByRole("switch", { name: "Only people invited" })).toBeChecked();
});
