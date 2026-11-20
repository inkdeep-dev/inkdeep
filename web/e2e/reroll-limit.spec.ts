import { expect, test } from "@playwright/test";

import {
  DEFAULT_MAX_REROLLS,
  chooseScenario,
  createGame,
  rerollsRemaining,
} from "./helpers";

test("enforces the shared reroll limit in the UI and the API", async ({ page, request }) => {
  const uuid = await createGame(page, "Reroll Hero");

  const rerollScenarios = page.getByRole("button", { name: "Reroll Scenarios" });
  await expect(rerollsRemaining(page, DEFAULT_MAX_REROLLS)).toBeVisible();
  await expect(rerollScenarios).toBeEnabled();

  for (let remaining = DEFAULT_MAX_REROLLS - 1; remaining >= 0; remaining -= 1) {
    await rerollScenarios.click();
    await expect(page.getByText("Scenarios Rerolled!", { exact: true })).toBeVisible();
    await expect(rerollsRemaining(page, remaining)).toBeVisible();
  }

  await expect(rerollScenarios).toBeDisabled();

  // Scenario pickers still work with the reroll pool exhausted.
  await chooseScenario(page, 1);
  await expect(rerollsRemaining(page, 0)).toBeVisible();
  await expect(page.getByRole("button", { name: "Reroll Characters" })).toBeDisabled();

  // The API enforces the same limit when the UI is bypassed.
  const response = await request.post(`/api/games/${uuid}/reroll-scenarios`);
  expect(response.status()).toBe(409);
  expect(await response.json()).toEqual({ detail: "No rerolls remaining" });
});
