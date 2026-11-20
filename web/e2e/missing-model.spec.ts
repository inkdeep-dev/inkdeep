import { expect, test } from "@playwright/test";

import { NO_MODEL_API_URL } from "./targets";

const MISSING_MODEL_DETAIL = "No model is configured. Set OPENAI_API_KEY or GOOGLE_API_KEY.";

test("shows a clear error when the server has no model configured", async ({ page, request }) => {
  // The extra API instance starts without provider credentials, so every
  // model-backed route answers 503. Forward the page's API traffic to it so the
  // browser keeps talking to a single origin.
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const response = await route.fetch({ url: `${NO_MODEL_API_URL}${url.pathname}${url.search}` });
    await route.fulfill({ response });
  });

  // The API reports the missing configuration instead of failing to boot.
  const health = await request.get(`${NO_MODEL_API_URL}/health`);
  expect(health.ok()).toBe(true);
  const create = await request.post(`${NO_MODEL_API_URL}/api/games`, {
    data: { mode: "fantasy", heroName: "No Model Hero" },
  });
  expect(create.status()).toBe(503);
  expect(await create.json()).toEqual({ detail: MISSING_MODEL_DETAIL });

  await page.goto("/");
  await page.getByRole("button", { name: "Start Your Adventure" }).click();
  await expect(page.getByRole("heading", { name: "Prepare Your Journey" })).toBeVisible();
  await page.getByLabel("Hero Name").fill("No Model Hero");
  await page.getByRole("button", { name: "Embark on Adventure" }).click();

  await expect(page.getByText("Error", { exact: true })).toBeVisible();
  await expect(page.getByText("Failed to create adventure. Please try again.", { exact: true })).toBeVisible();

  // The player is returned to setup instead of a blank loading screen and can
  // try again once the name is re-entered.
  await expect(page.getByRole("heading", { name: "Prepare Your Journey" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Weaving Your Destiny" })).toHaveCount(0);

  const nameInput = page.getByLabel("Hero Name");
  await expect(nameInput).toHaveValue("");
  await nameInput.fill("Second Try");
  await expect(page.getByRole("button", { name: "Embark on Adventure" })).toBeEnabled();
});
