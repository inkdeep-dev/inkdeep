import { expect, test, type Page } from "@playwright/test";

import { expectNoHorizontalOverflow } from "./helpers";

async function expectNamedInteractiveControls(page: Page) {
  const unnamed = await page.locator("button, a, input, select, textarea").evaluateAll(
    (elements) =>
      elements
        .filter((element) => !element.closest('[aria-hidden="true"]'))
        .filter((element) => {
          if (element.hasAttribute("disabled")) return false;
          const label =
            element.getAttribute("aria-label") ||
            element.textContent?.trim() ||
            (element.id &&
              document.querySelector(`label[for="${element.id}"]`)?.textContent?.trim()) ||
            element.closest("label")?.textContent?.trim() ||
            element.getAttribute("title");
          return !label;
        })
        .map((element) => element.outerHTML.slice(0, 120)),
  );
  expect(unnamed).toEqual([]);
}

test("the core flow works with the keyboard alone and every control has a name", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "INKDEEP" })).toBeVisible();
  await expectNamedInteractiveControls(page);

  await page.getByRole("button", { name: "Enter the dungeon" }).focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Prepare Your Journey", level: 1 }),
  ).toBeVisible();
  await expectNamedInteractiveControls(page);

  await page.getByLabel("Hero Name").focus();
  await page.keyboard.press(process.platform === "darwin" ? "Meta+A" : "Control+A");
  await page.keyboard.type("Keyboard Hero");
  await page.getByRole("button", { name: "Embark on Adventure" }).focus();
  await page.keyboard.press("Enter");

  await expect(
    page.getByRole("heading", { name: "Choose Your Hero" }),
  ).toBeVisible();
  await expectNamedInteractiveControls(page);
  await page.getByRole("button", { name: "Become This Hero" }).first().focus();
  await page.keyboard.press("Enter");

  await expect(
    page.getByRole("heading", { name: "Keyboard Hero's Adventure" }),
  ).toBeVisible();
  await expectNamedInteractiveControls(page);
  await page.getByRole("button", { name: "Cross carefully" }).focus();
  await page.keyboard.press("Enter");

  await expect(page.getByRole("heading", { name: /^(Success|Setback)$/ })).toBeVisible();
  await page.getByRole("button", { name: /Continue to Next Floor/ }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Floor 2 of 15")).toBeVisible();
});

test("reduced motion disables fade and transition animation", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");

  const durations = await page.evaluate(() => {
    const animated = document.querySelector(".animate-fade-in");
    const shell = document.querySelector("main");
    return {
      animation: animated ? getComputedStyle(animated).animationDuration : "",
      transition: shell ? getComputedStyle(shell).transitionDuration : "",
    };
  });

  // The global reduced-motion rule clamps durations to 0.01ms (1e-05s).
  expect(Number.parseFloat(durations.animation) * 1000).toBeLessThanOrEqual(0.05);
  expect(Number.parseFloat(durations.transition) * 1000).toBeLessThanOrEqual(0.05);
});

test("landing and setup hold at 320px and a 200% zoom equivalent", async ({ page }) => {
  for (const viewport of [
    { width: 320, height: 640 },
    { width: 640, height: 800 },
  ]) {
    await page.setViewportSize(viewport);
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "INKDEEP" })).toBeVisible();
    await expectNoHorizontalOverflow(page);

    await page.getByRole("button", { name: "Enter the dungeon" }).click();
    await expect(
      page.getByRole("heading", { name: "Prepare Your Journey", level: 1 }),
    ).toBeVisible();
    await expectNoHorizontalOverflow(page);
  }
});
