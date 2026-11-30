import { expect, test } from "@playwright/test";

import { chooseCharacter, createGame, expectNoHorizontalOverflow } from "./helpers";

const viewports = [
  { width: 390, height: 844 },
  { width: 768, height: 900 },
  { width: 1024, height: 900 },
  { width: 1280, height: 900 },
];

for (const viewport of viewports) {
  test(`github backlink stays quiet at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto("/");

    const link = page.getByRole("link", { name: "View the Inkdeep source on GitHub" });
    await expect(link).toBeVisible();
    await expectNoHorizontalOverflow(page);

    await createGame(page, "Link Hero");
    await chooseCharacter(page, 0, "Link Hero");

    await expect(link).toBeVisible();
    await expect(link).toBeInViewport();
    await expectNoHorizontalOverflow(page);
  });
}
