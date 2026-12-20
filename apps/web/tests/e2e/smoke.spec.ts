import { expect, test } from "@playwright/test";

test("the landing page renders without console errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));

  await page.goto("/");

  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  expect(errors).toEqual([]);
});

test("the chosen theme survives a reload", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");

  // A click before React has hydrated the page does nothing, so click until it takes effect.
  await expect(async () => {
    await page.getByRole("button", { name: "Switch theme" }).click();
    await expect(page.locator("html")).toHaveClass(/dark/, { timeout: 1_000 });
  }).toPass();

  await page.reload();
  await expect(page.locator("html")).toHaveClass(/dark/);
});

test("the server and the browser both reach the API", async ({ page, request }) => {
  // Rendered on the server, before any JavaScript runs.
  expect(await (await request.get("/status")).text()).toContain("All systems are working.");

  await page.goto("/status");
  // React mounts everything twice in development, which cancels the request of a very early click.
  await expect(async () => {
    const response = page.waitForResponse("**/api/readyz", { timeout: 2000 });
    await page.getByRole("button", { name: "Check again" }).click();
    expect((await response).status()).toBe(200);
  }).toPass();
  await expect(page.getByRole("status")).toHaveText("All systems are working.");
});

test("an unknown address shows the not-found page", async ({ page }) => {
  const response = await page.goto("/no-such-page");

  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
});
