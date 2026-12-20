import { expect, test } from "@playwright/test";

import { linkFromEmail, logIn, register, signUp, uniqueEmail } from "./helpers";

test("register, verify, log in and log out", async ({ page, request, context }) => {
  const email = uniqueEmail();
  await register(page, email);

  await page.goto("/login");
  await logIn(page, email);
  await expect(
    page.getByRole("heading", { name: "Verify your email address first" }),
  ).toBeVisible();

  await page.goto(await linkFromEmail(request, email, "/verify-email"));
  await page.getByRole("button", { name: "Verify email address" }).click();
  await page.getByRole("link", { name: "Log in" }).click();
  await logIn(page, email);
  await expect(page.getByRole("heading", { name: "Ada's space" })).toBeVisible();

  const cookies = await context.cookies();
  const session = cookies.find(({ name }) => name === "sid");
  expect(session).toMatchObject({ httpOnly: true, sameSite: "Lax", path: "/" });

  // Someone who is logged in has no use for the login page.
  const home = page.url();
  await page.goto("/login");
  await expect(page).toHaveURL(home);

  await page.getByRole("button", { name: "Ada's space" }).click();
  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL("/login");
  expect(await context.cookies()).toEqual([]);

  // The old session is dead, not just forgotten by this browser.
  await context.addCookies([session!]);
  await page.goto(home);
  await expect(page).toHaveURL("/login");
});

test("a protected page asks for a login first and then opens", async ({
  page,
  context,
  request,
}) => {
  const email = await signUp(page, request);
  const workspace = new URL(page.url()).pathname;
  await context.clearCookies();

  await page.goto(`${workspace}?from=bookmark`);
  await expect(page).toHaveURL(
    `/login?${new URLSearchParams({ next: `${workspace}?from=bookmark` })}`,
  );
  await logIn(page, email);

  await expect(page).toHaveURL(`${workspace}?from=bookmark`);
});
