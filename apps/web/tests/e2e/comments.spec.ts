import { expect, type Page, test } from "@playwright/test";

import { linkFromEmail, signUp } from "./helpers";

const contentOf = (page: Page) => page.getByRole("textbox", { name: "Page content" });

const saved = (page: Page) =>
  expect(page.locator("[role=status][data-status]")).toHaveAttribute("data-status", "saved");

async function openNewPage(page: Page, title: string) {
  await page.getByRole("button", { name: "New page" }).first().click();
  const titleBox = page.getByRole("textbox", { name: "Title" });
  await expect(titleBox).toHaveValue("");
  await titleBox.focus();
  await page.keyboard.type(title);
  await page.keyboard.press("Enter");
  await expect(contentOf(page)).toBeFocused();
}

test("a comment on selected text is answered, resolved and reopened", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Launch plan");
  await page.keyboard.type("Ship the beta on Friday.");
  await page.keyboard.press("Shift+Home");
  await page
    .getByRole("toolbar", { name: "Formatting" })
    .getByRole("button", { name: "Comment" })
    .click();

  const panel = page.getByRole("complementary", { name: "Comments" });
  await panel.getByRole("textbox", { name: "Add a comment…" }).fill("Can we move it to Thursday?");
  await page.keyboard.press("Enter");
  const thread = panel.getByRole("article", { name: "Comments on “Ship the beta on Friday.”" });
  await expect(thread.getByText("Can we move it to Thursday?")).toBeVisible();
  await expect(contentOf(page).locator(".comment-highlight")).toHaveText(
    "Ship the beta on Friday.",
  );

  await thread.getByRole("textbox", { name: "Reply…" }).fill("Thursday works.");
  await page.keyboard.press("Enter");
  await expect(thread.getByText("Thursday works.")).toBeVisible();
  await saved(page);

  // The text keeps the thread, and the thread its replies.
  await page.reload();
  await expect(contentOf(page).locator(".comment-highlight")).toHaveText(
    "Ship the beta on Friday.",
  );
  await contentOf(page).locator(".comment-highlight").click();
  await expect(thread.getByText("Thursday works.")).toBeVisible();

  await thread.getByRole("button", { name: "Resolve" }).click();
  await expect(thread).toBeHidden();
  await expect(contentOf(page).locator(".comment-highlight")).toHaveCount(0);
  await panel.getByRole("radio", { name: "Resolved" }).click();
  await thread.getByRole("button", { name: "Reopen" }).click();
  await panel.getByRole("radio", { name: "Open" }).click();
  await expect(thread).toBeVisible();
  await expect(contentOf(page).locator(".comment-highlight")).toHaveCount(1);
});

test("a mention in a comment reaches the inbox of the person mentioned", async ({
  page,
  browser,
  request,
}) => {
  await signUp(page, request);
  const bob = await (await browser.newContext()).newPage();
  const bobEmail = await signUp(bob, request, "Bob");

  await page.getByRole("button", { name: "Ada's space" }).click();
  await page.getByRole("menuitem", { name: "New workspace" }).click();
  await page.getByLabel("Name").fill("Studio");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await page.getByRole("main").getByRole("button", { name: "Invite people" }).click();
  const members = page.getByRole("dialog");
  await members.getByLabel("Invite by email").fill(bobEmail);
  await members.getByRole("button", { name: "Invite", exact: true }).click();
  await bob.goto(await linkFromEmail(request, bobEmail, "/invitations"));
  await bob.getByRole("button", { name: "Join" }).click();
  await expect(bob.getByRole("heading", { name: "Studio" })).toBeVisible();
  await page.keyboard.press("Escape");

  await openNewPage(page, "Brand colors");
  await page.keyboard.type("Blue and orange.");
  await saved(page);
  await page.getByRole("button", { name: "Comments" }).click();
  const panel = page.getByRole("complementary", { name: "Comments" });
  await panel.getByRole("textbox", { name: "Comment on this page…" }).click();
  await page.keyboard.type("@bob");
  await page.getByRole("option", { name: /^Bob/ }).click();
  await page.keyboard.type("what do you think?");
  await page.keyboard.press("Enter");
  await expect(panel.getByText("what do you think?")).toBeVisible();

  // Bob hears about it without loading the page again.
  const inbox = bob.getByRole("button", { name: "Inbox, 1 unread" });
  await expect(inbox).toBeVisible({ timeout: 15_000 });
  await inbox.click();
  await bob
    .getByRole("list", { name: "Notifications" })
    .getByRole("button", { name: /Ada mentioned you in a comment on.*Brand colors/ })
    .click();
  await expect(bob.getByRole("textbox", { name: "Title" })).toHaveValue("Brand colors");
  const bobPanel = bob.getByRole("complementary", { name: "Comments" });
  await expect(bobPanel.getByText("what do you think?")).toBeVisible();
  await expect(bob.getByRole("button", { name: "Inbox", exact: true })).toBeVisible();

  await bobPanel.getByRole("textbox", { name: "Reply…" }).fill("Love it.");
  await bob.keyboard.press("Enter");
  // Ada sees the reply, and hears about it, as it happens.
  await expect(panel.getByText("Love it.")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("button", { name: "Inbox, 1 unread" })).toBeVisible();
});
