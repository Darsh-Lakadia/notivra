import { expect, test } from "@playwright/test";

import { linkFromEmail, openSettings, signUp } from "./helpers";

test("create a workspace, invite someone and manage their role", async ({
  page,
  browser,
  request,
}) => {
  await signUp(page, request);
  const bob = await (await browser.newContext()).newPage();
  const bobEmail = await signUp(bob, request, "Bob");

  await page.getByRole("button", { name: "Ada's space" }).click();
  await page.getByRole("menuitem", { name: "New workspace" }).click();
  await page.getByLabel("Name").fill("Engines");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Engines" })).toBeVisible();

  await page.getByRole("main").getByRole("button", { name: "Invite people" }).click();
  const members = page.getByRole("dialog");
  await members.getByLabel("Invite by email").fill(bobEmail);
  await members.getByRole("button", { name: "Invite", exact: true }).click();
  await expect(
    members.getByRole("button", { name: `Withdraw invitation to ${bobEmail}` }),
  ).toBeVisible();

  await bob.goto(await linkFromEmail(request, bobEmail, "/invitations"));
  await expect(bob.getByText("Ada invited you as member")).toBeVisible();
  await bob.getByRole("button", { name: "Join" }).click();
  await expect(bob.getByRole("heading", { name: "Engines" })).toBeVisible();
  await expect(bob.getByRole("button", { name: "Invite people" })).toBeHidden();

  // The last used workspace opens first.
  await bob.goto("/home");
  await expect(bob.getByRole("heading", { name: "Engines" })).toBeVisible();

  await page.reload();
  const dialog = await openSettings(page, "Members");
  await dialog.getByRole("button", { name: "Role of Bob: Member" }).click();
  await page.getByRole("menuitem", { name: "Guest" }).click();
  await expect(dialog.getByRole("button", { name: "Role of Bob: Guest" })).toBeVisible();
  await bob.reload();
  const guestSettings = await openSettings(bob, "General");
  await expect(guestSettings.getByRole("button", { name: "Members" })).toBeHidden();

  await dialog.getByRole("button", { name: "Role of Bob: Guest" }).click();
  await page.getByRole("menuitem", { name: "Remove from workspace" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Remove" }).click();
  await expect(dialog.getByText(bobEmail)).toBeHidden();
  await bob.reload();
  await expect(bob.getByRole("heading", { name: "Page not found" })).toBeVisible();
  await bob.context().close();
});

test("rename, delete and restore a workspace", async ({ page, request }) => {
  await signUp(page, request);
  await page.getByRole("button", { name: "Ada's space" }).click();
  await page.getByRole("menuitem", { name: "New workspace" }).click();
  await page.getByLabel("Name").fill("Draft");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Draft" })).toBeVisible();

  let dialog = await openSettings(page, "General");
  await dialog.getByRole("button", { name: "Change workspace icon" }).click();
  await page.getByLabel("Search emoji").fill("rocket");
  await page.getByRole("gridcell", { name: "rocket" }).click();
  await dialog.getByLabel("Name").fill("Launch");
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Launch", includeHidden: true })).toContainText(
    "🚀",
  );

  await dialog.getByRole("button", { name: "Delete workspace" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Delete workspace" }).click();
  await expect(page.getByRole("heading", { name: "Ada's space" })).toBeVisible();

  dialog = await openSettings(page, "Deleted workspaces");
  await dialog.getByRole("button", { name: "Restore Launch" }).click();
  await expect(page.getByRole("heading", { name: "Launch" })).toBeVisible();
});

test("the sidebar stays closed after a reload, and covers the page on phones", async ({
  page,
  request,
}) => {
  await signUp(page, request);
  const sidebar = page.getByRole("navigation", { name: "Workspace" });
  await page.keyboard.press("Control+\\");
  await expect(sidebar).toBeHidden();
  await page.reload();
  await expect(page.getByRole("button", { name: "Open sidebar" })).toBeVisible();
  await expect(sidebar).toBeHidden();
  await page.getByRole("button", { name: "Open sidebar" }).click();
  await expect(sidebar).toBeVisible();

  await page.setViewportSize({ width: 390, height: 800 });
  await expect(sidebar).toBeHidden();
  await page.getByRole("button", { name: "Open sidebar" }).click();
  await sidebar.getByRole("link", { name: "Home" }).click();
  await expect(sidebar).toBeHidden();
});
