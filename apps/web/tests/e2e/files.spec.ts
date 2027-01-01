import { expect, type Page, test } from "@playwright/test";

import { openSettings, signUp } from "./helpers";

// Small real files, so that the API recognizes them by their content.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAYAAABytg0kAAAAEUlEQVR4nGM4EaDxH4QZYAwAT/QI/XT94xkAAAAASUVORK5CYII=",
  "base64",
);
const PDF = Buffer.from("%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n");

const contentOf = (page: Page) => page.getByRole("textbox", { name: "Page content" });

async function openNewPage(page: Page, title: string) {
  await page.getByRole("button", { name: "New page" }).first().click();
  const titleBox = page.getByRole("textbox", { name: "Title" });
  await expect(titleBox).toHaveValue("");
  // Until the page is loaded, the title cannot be typed in.
  await expect(titleBox).toBeEditable();
  await expect(titleBox).toBeFocused();
  await page.keyboard.type(title);
  await page.keyboard.press("Enter");
  await expect(contentOf(page)).toBeFocused();
}

/** Chooses files in the dialog that the action opens. */
async function choose(
  page: Page,
  action: () => Promise<void>,
  files: { name: string; mimeType: string; buffer: Buffer }[],
) {
  const chooser = page.waitForEvent("filechooser");
  await action();
  await (await chooser).setFiles(files);
}

test("images and files go on a page, and stay there", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Trip");

  await page.keyboard.type("/image");
  await page.getByRole("option", { name: "Image" }).click();
  await choose(page, () => page.getByRole("button", { name: "Upload an image" }).click(), [
    { name: "beach.png", mimeType: "image/png", buffer: PNG },
  ]);
  const image = contentOf(page).locator(".media-block img");
  await expect(image).toBeVisible();
  await expect(image).toHaveJSProperty("complete", true);

  // The empty part below the content starts a new line at the end.
  await page.locator(".cursor-text[aria-hidden]").click();
  await expect(contentOf(page)).toBeFocused();
  await page.keyboard.type("/file");
  await choose(page, () => page.getByRole("option", { name: "File" }).click(), [
    { name: "plan.pdf", mimeType: "application/pdf", buffer: PDF },
  ]);
  const link = contentOf(page).getByRole("link", { name: "plan.pdf", exact: true });
  await expect(link).toBeVisible();

  await page.reload();
  await expect(contentOf(page).locator(".media-block img")).toHaveJSProperty("naturalWidth", 2);
  await expect(link).toHaveAttribute("href", /\/api\/v1\/files\/.+\/content$/);
  const download = await page.request.get(await link.getAttribute("href").then((href) => href!));
  expect(await download.body()).toEqual(PDF);
});

test("a file that pretends to be an image is refused", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Tricks");

  await page.keyboard.type("/image");
  await page.getByRole("option", { name: "Image" }).click();
  await choose(page, () => page.getByRole("button", { name: "Upload an image" }).click(), [
    { name: "cat.png", mimeType: "image/png", buffer: Buffer.from("MZ not really a picture") },
  ]);

  await expect(contentOf(page).getByRole("alert")).toContainText("does not match its type");
  await page.getByRole("button", { name: "Remove" }).click();
  await expect(contentOf(page).locator(".media-block")).toHaveCount(0);
});

test("cover, icon, width and lock", async ({ page, request }) => {
  await signUp(page, request);
  await openNewPage(page, "Look");
  const title = page.getByRole("textbox", { name: "Title" });

  await title.hover();
  await page.getByRole("button", { name: "Add cover" }).click();
  await page.getByRole("button", { name: "Change cover" }).click();
  await choose(page, () => page.getByRole("button", { name: "Upload an image" }).click(), [
    { name: "cover.png", mimeType: "image/png", buffer: PNG },
  ]);
  await expect(page.locator(".group\\/cover img")).toHaveAttribute("src", /\/api\/v1\/files\//);

  await title.hover();
  await page.getByRole("button", { name: "Add icon" }).click();
  await choose(page, () => page.getByRole("button", { name: "Upload", exact: true }).click(), [
    { name: "icon.png", mimeType: "image/png", buffer: PNG },
  ]);
  const sidebar = page.getByRole("complementary", { name: "Sidebar" });
  await expect(sidebar.getByRole("link", { name: "Look" }).locator("img")).toBeVisible();

  await page.getByRole("button", { name: "Actions for Look" }).last().click();
  await page.getByRole("menuitemcheckbox", { name: "Lock page" }).click();
  await expect(page.getByText("This page is locked")).toBeVisible();
  await expect(contentOf(page)).toHaveAttribute("contenteditable", "false");
  await page.getByRole("button", { name: "Unlock" }).click();
  await expect(contentOf(page)).toHaveAttribute("contenteditable", "true");
});

test("a profile picture", async ({ page, request }) => {
  await signUp(page, request);
  const settings = await openSettings(page, "Account");

  await choose(page, async () => {
    await settings.getByRole("button", { name: "Change picture" }).click();
    await page.getByRole("menuitem", { name: "Upload a picture" }).click();
  }, [{ name: "me.png", mimeType: "image/png", buffer: PNG }]);

  await expect(settings.locator("[data-slot=avatar-image]")).toBeVisible();
});
