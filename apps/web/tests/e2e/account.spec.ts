import { expect, test } from "@playwright/test";

import { linkFromEmail, logIn, openSettings, signUp, uniqueEmail } from "./helpers";

test("a forgotten password can be replaced", async ({ page, context, request }) => {
  const email = await signUp(page, request);
  await context.clearCookies();

  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await expect(page.getByRole("heading", { name: "Reset your password" })).toBeVisible();
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Send link" }).click();
  await expect(page.getByRole("heading", { name: "Check your inbox" })).toBeVisible();

  const link = await linkFromEmail(request, email, "/reset-password");
  await page.goto(link);
  await page.getByLabel("New password").fill("an entirely new one");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByRole("heading", { name: "Your password is changed" })).toBeVisible();

  await page.getByRole("link", { name: "Log in" }).click();
  await logIn(page, email);
  await expect(page.getByText("The email address or password is wrong.")).toBeVisible();
  await logIn(page, email, "an entirely new one");
  await expect(page.getByRole("heading", { name: "Ada's space" })).toBeVisible();
});

test("logging out a device ends its session", async ({ page, browser, request }) => {
  const email = await signUp(page, request);
  const phone = await browser.newContext({
    userAgent: "Mozilla/5.0 (iPhone) Version/18.0 Safari/604.1",
  });
  const phonePage = await phone.newPage();
  await phonePage.goto("/login");
  await logIn(phonePage, email);
  await expect(phonePage.getByRole("heading", { name: "Ada's space" })).toBeVisible();

  const dialog = await openSettings(page, "Devices");
  await expect(dialog.getByText("This device")).toBeVisible();
  await dialog.getByRole("button", { name: "Log out Safari on iPhone" }).click();
  await expect(dialog.getByText("Safari on iPhone")).toBeHidden();

  // Without a page load: the next request of the open page finds out.
  await phonePage.getByRole("button", { name: "Settings", exact: true }).click();
  await phonePage.getByRole("dialog").getByRole("button", { name: "Devices" }).click();
  await expect(phonePage).toHaveURL(/\/login\?next=/);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Ada's space" })).toBeVisible();
  await phone.close();
});

test("change the name and the email address", async ({ page, request }) => {
  await signUp(page, request);
  const dialog = await openSettings(page, "Account");
  await dialog.getByLabel("Name").fill("Ada Lovelace");
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Name saved")).toBeVisible();

  const newEmail = uniqueEmail();
  await dialog.getByRole("button", { name: "Change email" }).click();
  const form = page.getByRole("dialog", { name: "Change email" });
  await form.getByLabel("New email").fill(newEmail);
  await form.getByLabel("Password", { exact: true }).fill("not my password");
  await form.getByRole("button", { name: "Send link" }).click();
  await expect(form.getByRole("alert")).toBeVisible();
  await form.getByLabel("Password", { exact: true }).fill("correct horse battery");
  await form.getByRole("button", { name: "Send link" }).click();
  await expect(page.getByRole("dialog", { name: "Check your inbox" })).toBeVisible();

  await page.goto(await linkFromEmail(request, newEmail, "/confirm-email"));
  await page.getByRole("button", { name: "Confirm email address" }).click();
  await page.getByRole("link", { name: "Continue" }).click();
  const settings = await openSettings(page, "Account");
  await expect(settings.getByText(newEmail)).toBeVisible();
  await expect(settings.getByLabel("Name")).toHaveValue("Ada Lovelace");
});
