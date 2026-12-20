import { type APIRequestContext, expect, type Page } from "@playwright/test";

const MAILPIT = process.env.E2E_MAILPIT_URL ?? "http://localhost:18025";
export const PASSWORD = "correct horse battery";

export const uniqueEmail = () => `e2e-${crypto.randomUUID()}@example.com`;

/** Wait for an email whose link leads to `path`, and return that link. */
export async function linkFromEmail(
  request: APIRequestContext,
  to: string,
  path: string,
): Promise<string> {
  let link: string | undefined;
  await expect(async () => {
    const search = await request.get(`${MAILPIT}/api/v1/search`, { params: { query: `to:${to}` } });
    const { messages } = (await search.json()) as { messages: { ID: string }[] };
    for (const { ID } of messages) {
      const message = await request.get(`${MAILPIT}/api/v1/message/${ID}`);
      const { Text } = (await message.json()) as { Text: string };
      link ??= Text.match(/http\S+/g)?.find((url) => new URL(url).pathname === path);
    }
    expect(link).toBeDefined();
  }).toPass({ timeout: 20_000 });
  return link!;
}

export async function register(page: Page, email: string, name = "Ada") {
  await page.goto("/register");
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Check your inbox" })).toBeVisible();
}

/** Fill in the login form that is open now. */
export async function logIn(page: Page, email: string, password = PASSWORD) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
}

/** Create an account and end up in its personal workspace. Returns the email address. */
export async function signUp(page: Page, request: APIRequestContext, name = "Ada") {
  const email = uniqueEmail();
  await register(page, email, name);
  await page.goto(await linkFromEmail(request, email, "/verify-email"));
  await page.getByRole("button", { name: "Verify email address" }).click();
  await page.getByRole("link", { name: "Log in" }).click();
  await logIn(page, email);
  await expect(page.getByRole("heading", { name: `${name}'s space` })).toBeVisible();
  return email;
}

/** Open a section of the settings and return the dialog. */
export async function openSettings(page: Page, section: string) {
  const dialog = page.getByRole("dialog");
  // Right after a page load, React may not listen to clicks yet.
  await expect(async () => {
    await page.getByRole("button", { name: "Settings", exact: true }).click({ timeout: 1000 });
    await expect(dialog).toBeVisible({ timeout: 1000 });
  }).toPass();
  await dialog.getByRole("button", { name: section, exact: true }).click();
  await expect(dialog.getByRole("heading", { name: section, level: 2 })).toBeVisible();
  return dialog;
}
