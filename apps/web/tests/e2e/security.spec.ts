import { expect, test } from "@playwright/test";

import { signUp } from "./helpers";

const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAYAAABytg0kAAAAEUlEQVR4nGM4EaDxH4QZYAwAT/QI/XT94xkAAAAASUVORK5CYII=",
  "base64",
);

test("the Content-Security-Policy blocks nothing the app needs", async ({ page, request }) => {
  const blocked: string[] = [];
  page.on("console", (message) => {
    if (message.text().includes("Content Security Policy")) blocked.push(message.text());
  });

  const response = await page.goto("/login");
  const policy = (await response?.headerValue("content-security-policy")) ?? "";
  expect(policy).toContain("'strict-dynamic'");
  expect(policy).toContain("frame-ancestors 'none'");

  await signUp(page, request);
  await page.getByRole("button", { name: "New page" }).first().click();
  await expect(page.getByRole("textbox", { name: "Title" })).toBeEditable();
  await page.keyboard.type("Photos");
  await page.keyboard.press("Enter");
  // An upload goes straight to the storage, and the picture comes from there.
  await page.keyboard.type("/image");
  await page.getByRole("option", { name: "Image" }).click();
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Upload an image" }).click();
  await (await chooser).setFiles({ name: "a.png", mimeType: "image/png", buffer: PNG });
  const image = page.getByRole("textbox", { name: "Page content" }).locator(".media-block img");
  await expect(image).toHaveJSProperty("complete", true);
  await expect(image).not.toHaveJSProperty("naturalWidth", 0);

  expect(blocked).toEqual([]);
});

test("the API's answers cannot be framed, sniffed or cached", async ({ request }) => {
  const response = await request.get("/api/healthz");
  expect(response.headers()["x-content-type-options"]).toBe("nosniff");
  expect(response.headers()["content-security-policy"]).toContain("default-src 'none'");
  expect(response.headers()["cache-control"]).toBe("no-store");
});
