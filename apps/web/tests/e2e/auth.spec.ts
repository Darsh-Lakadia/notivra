import { type APIRequestContext, expect, type Page, test } from "@playwright/test";

const MAILPIT = process.env.E2E_MAILPIT_URL ?? "http://localhost:58025";
const PASSWORD = "correct horse battery";

const uniqueEmail = () => `e2e-${crypto.randomUUID()}@example.com`;

/** Wait for an email and return the link in it. */
async function linkFromEmail(request: APIRequestContext, to: string): Promise<string> {
  let link: string | undefined;
  await expect(async () => {
    const search = await request.get(`${MAILPIT}/api/v1/search`, { params: { query: `to:${to}` } });
    const { messages } = (await search.json()) as { messages: { ID: string }[] };
    const message = await request.get(`${MAILPIT}/api/v1/message/${messages[0]?.ID}`);
    link = /http\S+/.exec(((await message.json()) as { Text: string }).Text)?.[0];
    expect(link).toBeDefined();
  }).toPass({ timeout: 20_000 });
  return link!;
}

async function register(page: Page, email: string) {
  await page.goto("/register");
  await page.getByLabel("Name").fill("Ada");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Check your inbox" })).toBeVisible();
}

async function logIn(page: Page, email: string) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
}

test("register, verify, log in and log out", async ({ page, request, context }) => {
  const email = uniqueEmail();
  await register(page, email);

  await page.goto("/login");
  await logIn(page, email);
  await expect(
    page.getByRole("heading", { name: "Verify your email address first" }),
  ).toBeVisible();

  await page.goto(await linkFromEmail(request, email));
  await page.getByRole("button", { name: "Verify email address" }).click();
  await page.getByRole("link", { name: "Log in" }).click();
  await logIn(page, email);
  await expect(page.getByRole("heading", { name: "Welcome, Ada" })).toBeVisible();

  const cookies = await context.cookies();
  const session = cookies.find(({ name }) => name === "sid");
  expect(session).toMatchObject({ httpOnly: true, sameSite: "Lax", path: "/" });

  // Someone who is logged in has no use for the login page.
  await page.goto("/login");
  await expect(page).toHaveURL("/home");

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL("/login");
  expect(await context.cookies()).toEqual([]);

  // The old session is dead, not just forgotten by this browser.
  await context.addCookies([session!]);
  await page.goto("/home");
  await expect(page).toHaveURL("/login");
});

test("a protected page asks for a login first and then opens", async ({ page, request }) => {
  const email = uniqueEmail();
  await register(page, email);
  await page.goto(await linkFromEmail(request, email));
  await page.getByRole("button", { name: "Verify email address" }).click();
  await expect(page.getByRole("link", { name: "Log in" })).toBeVisible();

  await page.goto("/home?from=bookmark");
  await expect(page).toHaveURL("/login?next=%2Fhome%3Ffrom%3Dbookmark");
  await logIn(page, email);

  await expect(page).toHaveURL("/home?from=bookmark");
});
