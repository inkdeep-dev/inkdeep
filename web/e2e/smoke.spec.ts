import { expect, test } from "@playwright/test";

test("landing page and deterministic API are available", async ({ page, request }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "INKDEEP" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Enter the dungeon" })).toBeVisible();
  const repoLink = page.getByRole("link", { name: "View the Inkdeep source on GitHub" });
  await expect(repoLink).toHaveAttribute("href", "https://github.com/inkdeep-dev/inkdeep");
  await expect(repoLink).toHaveAttribute("target", "_blank");
  await expect(repoLink).toHaveAttribute("rel", "noopener noreferrer");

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
  // The scenario is fixed: creation returns no options and no model call.
  expect(game.scenarios).toEqual([]);
  expect(game.scenarioOptionSetId).toBeTruthy();
  expect(game.scenarioDescription).toBeTruthy();
  expect(game.characters).toHaveLength(3);
  expect(game.maxFloors).toBe(15);
});
