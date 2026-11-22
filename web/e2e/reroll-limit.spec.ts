import { expect, test } from "@playwright/test";

import {
  DEFAULT_MAX_REROLLS,
  chooseCharacter,
  createGame,
  rerollsRemaining,
} from "./helpers";

test("enforces the shared reroll limit in the UI and the API", async ({ page, request }) => {
  const uuid = await createGame(page, "Reroll Hero");

  const rerollCharacters = page.getByRole("button", { name: "Reroll Characters" });
  await expect(rerollsRemaining(page, DEFAULT_MAX_REROLLS)).toBeVisible();
  await expect(rerollCharacters).toBeEnabled();

  for (let remaining = DEFAULT_MAX_REROLLS - 1; remaining >= 0; remaining -= 1) {
    await rerollCharacters.click();
    await expect(page.getByText("Characters Rerolled!", { exact: true })).toBeVisible();
    await expect(rerollsRemaining(page, remaining)).toBeVisible();
  }

  await expect(rerollCharacters).toBeDisabled();

  // Hero picks still work with the reroll pool exhausted.
  await chooseCharacter(page, 1, "Reroll Hero");

  // The API enforces the same limit when the UI is bypassed.
  const response = await request.post(`/api/games/${uuid}/reroll-characters`);
  expect(response.status()).toBe(409);
  expect(await response.json()).toEqual({ detail: "No rerolls remaining" });
});
