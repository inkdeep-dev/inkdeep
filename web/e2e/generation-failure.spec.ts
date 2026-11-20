import { expect, test } from "@playwright/test";

import {
  ENCOUNTER_OPTIONS,
  OUTCOME_PATTERN,
  expectOutcome,
  ownActionInput,
  reachEncounter,
} from "./helpers";

const CHOICE_ROUTE = "**/api/games/*/choice";
const PROVIDER_ERROR = "Model provider request failed";

test("recovers from a generation failure and retries successfully", async ({ page }) => {
  await reachEncounter(page, "Retry Hero");

  // Fail the next generation at the network boundary; the fake model cannot
  // fail a single call because its failure mode is instance wide.
  await page.route(CHOICE_ROUTE, async (route) => {
    await route.fulfill({
      status: 502,
      contentType: "application/json",
      body: JSON.stringify({ detail: PROVIDER_ERROR }),
    });
  });

  await ownActionInput(page).fill("Charge across the bridge");
  await page.getByRole("button", { name: "Act" }).click();

  await expect(page.getByText("Action Failed", { exact: true })).toBeVisible();
  await expect(page.getByText(PROVIDER_ERROR, { exact: true })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: /^(Success|Setback)$/ }),
  ).toHaveCount(0);

  // The encounter stays playable and the typed action is preserved for the retry.
  await expect(page.getByRole("heading", { name: "Suggested actions:" })).toBeVisible();
  await expect(ownActionInput(page)).toHaveValue("Charge across the bridge");

  await page.unroute(CHOICE_ROUTE);
  await page.getByRole("button", { name: "Act" }).click();

  await expectOutcome(page, "Charge across the bridge");
  await expect(page.getByText(OUTCOME_PATTERN)).toHaveCount(1);
  await expect(page.getByRole("button", { name: ENCOUNTER_OPTIONS[0] })).toHaveCount(0);
});
