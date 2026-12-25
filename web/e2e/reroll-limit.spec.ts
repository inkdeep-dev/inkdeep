import { expect, test } from "@playwright/test";

import {
  DEFAULT_MAX_REROLLS,
  chooseCharacter,
  createGame,
  encounterForFloor,
  expectFloor,
  resolveFloor,
  rerollsRemaining,
} from "./helpers";

/**
 * The pinned seed makes floor 1 the first failed check. Floors 4 and 5 also
 * fail, which is exactly enough to spend the default three rerolls; floors 7
 * and 8 then fail with no budget left.
 */
async function resolveFloorWith(page: import("@playwright/test").Page, floor: number) {
  const encounter = encounterForFloor(floor);
  if (encounter.answer) {
    await resolveFloor(page, floor, encounter.answer);
    await expect(page.getByRole("heading", { name: "Success" })).toBeVisible();
    return;
  }
  await resolveFloor(page, floor, encounter.options.length > 0 ? undefined : "Press on carefully");
}

async function continueTo(page: import("@playwright/test").Page, floor: number) {
  await page.getByRole("button", { name: "Continue to Next Floor" }).click();
  await expectFloor(page, floor);
}

test("rerolls a failed check and enforces the shared limit", async ({ page, request }) => {
  const hero = "Reroll Hero";
  const uuid = await createGame(page, hero);
  await chooseCharacter(page, 0, hero);

  // Floor 1 fails. The failed check offers the full adventure budget.
  await resolveFloorWith(page, 1);
  await expect(page.getByRole("heading", { name: "Setback" })).toBeVisible();
  await expect(rerollsRemaining(page, DEFAULT_MAX_REROLLS)).toBeVisible();
  const reroll = page.getByTestId("reroll-check-button");
  await expect(reroll).toBeEnabled();

  await reroll.click();
  await expect(page.getByTestId("roll-rerolled")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Success" })).toBeVisible();
  // The budget stays visible in the HUD after the check succeeds.
  await expect(rerollsRemaining(page, DEFAULT_MAX_REROLLS - 1)).toBeVisible();

  // The second result stands: the API rejects another reroll of the same check.
  const repeated = await request.post(`/api/games/${uuid}/reroll-check`);
  expect(repeated.status()).toBe(409);
  expect(await repeated.json()).toEqual({ detail: "There is no failed check to reroll" });

  // Floors 2 and 3 succeed.
  await continueTo(page, 2);
  await resolveFloorWith(page, 2);
  await expect(page.getByRole("heading", { name: "Success" })).toBeVisible();
  await continueTo(page, 3);
  await resolveFloorWith(page, 3);
  await expect(page.getByRole("heading", { name: "Success" })).toBeVisible();

  // Floor 4 fails, and its reroll also succeeds.
  await continueTo(page, 4);
  await resolveFloorWith(page, 4);
  await expect(page.getByRole("heading", { name: "Setback" })).toBeVisible();
  await expect(rerollsRemaining(page, DEFAULT_MAX_REROLLS - 1)).toBeVisible();
  await page.getByTestId("reroll-check-button").click();
  await expect(page.getByTestId("roll-rerolled")).toBeVisible();
  await expect(rerollsRemaining(page, 1)).toBeVisible();

  // Floor 5 fails, and this reroll fails too, spending the last point.
  await continueTo(page, 5);
  await resolveFloorWith(page, 5);
  await expect(page.getByRole("heading", { name: "Setback" })).toBeVisible();
  await expect(rerollsRemaining(page, 1)).toBeVisible();
  await page.getByTestId("reroll-check-button").click();
  // A spark leaves the HUD counter and lands on the reroll card.
  await expect(page.getByTestId("reroll-spark")).toBeVisible();
  await expect(page.getByTestId("reroll-check-button")).toHaveCount(0);
  await expect(rerollsRemaining(page, 0)).toBeVisible();

  // Floor 6 succeeds; floor 7 fails with the budget already spent.
  await continueTo(page, 6);
  await resolveFloorWith(page, 6);
  await expect(page.getByRole("heading", { name: "Success" })).toBeVisible();
  await continueTo(page, 7);
  await resolveFloorWith(page, 7);
  await expect(page.getByRole("heading", { name: "Setback" })).toBeVisible();
  await expect(page.getByTestId("reroll-check-button")).toHaveCount(0);
  await continueTo(page, 8);
  await resolveFloorWith(page, 8);
  await expect(page.getByRole("heading", { name: "Setback" })).toBeVisible();
  await expect(page.getByTestId("reroll-check-button")).toHaveCount(0);
  await expect(rerollsRemaining(page, 0)).toBeVisible();

  // The retired hero-reroll route stays a 409 for one release.
  const legacy = await request.post(`/api/games/${uuid}/reroll-characters`);
  expect(legacy.status()).toBe(409);
  expect(await legacy.json()).toEqual({
    detail: "Rerolling heroes is no longer available; reroll a failed check instead",
  });
});
