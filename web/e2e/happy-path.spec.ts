import { expect, test } from "@playwright/test";

import {
  DEFAULT_MAX_FLOORS,
  ENCOUNTER_OPTIONS,
  EPILOGUE_TEXT,
  OUTCOME_TEXT,
  chooseCharacter,
  chooseScenario,
  createGame,
  expectOutcome,
  ownActionInput,
} from "./helpers";

test("plays a full adventure from landing to epilogue", async ({ page }) => {
  await createGame(page, "Happy Hero");
  await chooseScenario(page, 0);
  await chooseCharacter(page, 0, "Happy Hero");

  await expect(page.getByText(`Floor 1 of ${DEFAULT_MAX_FLOORS}`)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Combat Encounter" })).toBeVisible();
  for (const option of ENCOUNTER_OPTIONS) {
    await expect(page.getByRole("button", { name: option })).toBeVisible();
  }

  // First encounter through a suggested action.
  await page.getByRole("button", { name: ENCOUNTER_OPTIONS[0] }).click();
  await expectOutcome(page);

  // Second encounter through a free-form action.
  await page.getByRole("button", { name: "Continue to Next Floor" }).click();
  await expect(page.getByText(`Floor 2 of ${DEFAULT_MAX_FLOORS}`)).toBeVisible();
  await ownActionInput(page).fill("Sprint across the swaying planks");
  await page.getByRole("button", { name: "Act" }).click();
  await expectOutcome(page);

  // Remaining floors alternate between suggested actions.
  for (let floor = 3; floor <= DEFAULT_MAX_FLOORS; floor += 1) {
    await page.getByRole("button", { name: "Continue to Next Floor" }).click();
    await expect(page.getByText(`Floor ${floor} of ${DEFAULT_MAX_FLOORS}`)).toBeVisible();

    const choice = ENCOUNTER_OPTIONS[floor % ENCOUNTER_OPTIONS.length];
    await page.getByRole("button", { name: choice }).click();
    await expectOutcome(page);
  }

  await page.getByRole("button", { name: "Finish Adventure" }).click();

  await expect(page.getByRole("heading", { name: "Epilogue" })).toBeVisible();
  await expect(page.getByText(EPILOGUE_TEXT)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Adventure Complete!" })).toBeVisible();
  await expect(page.getByText(OUTCOME_TEXT)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Finish Adventure" })).toHaveCount(0);

  await page.getByRole("button", { name: "Begin New Adventure" }).click();
  await expect(page.getByRole("heading", { name: "INKDEEP" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start Your Adventure" })).toBeVisible();
});
