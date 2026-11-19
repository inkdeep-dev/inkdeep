import { expect, test } from "@playwright/test";

test("landing page and deterministic API are available", async ({ page, request }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "INKDEEP" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start Your Adventure" })).toBeVisible();

  const health = await request.get("http://127.0.0.1:8000/health");
  expect(health.ok()).toBe(true);
  expect(await health.json()).toEqual({ status: "ok" });

  const response = await request.post("/api/games", {
    data: { mode: "fantasy", heroName: "Smoke Tester" },
  });
  expect(response.status()).toBe(201);

  const game = await response.json();
  expect(game.uuid).toBeTruthy();
  expect(game.heroName).toBe("Smoke Tester");
  expect(game.scenarios).toHaveLength(3);
  expect(game.scenarioOptionSetId).toBeTruthy();
  expect(game.characters).toHaveLength(0);
});
