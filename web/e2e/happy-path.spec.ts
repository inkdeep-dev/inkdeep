import { expect, test } from "@playwright/test";

import {
  DEFAULT_MAX_FLOORS,
  ENCOUNTER_OPTIONS,
  EPILOGUE_TEXT,
  OUTCOME_PATTERN,
  chooseCharacter,
  createGame,
  encounterForFloor,
  expectFloor,
  expectOutcome,
  ownActionInput,
} from "./helpers";

test("plays a full adventure from landing to epilogue", async ({ page }) => {
  await createGame(page, "Happy Hero");
  await chooseCharacter(page, 0, "Happy Hero");

  await expectFloor(page, 1);
  for (const option of ENCOUNTER_OPTIONS) {
    await expect(page.getByRole("button", { name: option })).toBeVisible();
  }

  // First encounter through a suggested action.
  await page.getByRole("button", { name: ENCOUNTER_OPTIONS[0] }).click();
  await expectOutcome(page, ENCOUNTER_OPTIONS[0]);

  // Floor two is a story encounter, so only the free-form action is offered.
  await page.getByRole("button", { name: "Continue to Next Floor" }).click();
  await expectFloor(page, 2);
  await expect(page.getByRole("heading", { name: "Suggested actions:" })).toHaveCount(0);
  const freeAction = "Offer the ferryman a coin";
  await ownActionInput(page).fill(freeAction);
  await page.getByRole("button", { name: "Act" }).click();
  await expectOutcome(page, freeAction);

  // Later floors alternate between combat options and story free text.
  for (let floor = 3; floor <= DEFAULT_MAX_FLOORS; floor += 1) {
    await page.getByRole("button", { name: "Continue to Next Floor" }).click();
    await expectFloor(page, floor);

    const encounter = encounterForFloor(floor);
    if (encounter.type === "combat") {
      const choice = encounter.options[1] ?? encounter.options[0];
      await page.getByRole("button", { name: choice }).click();
      await expectOutcome(page, choice);
    } else {
      const action = `Wait and listen on floor ${floor}`;
      await ownActionInput(page).fill(action);
      await page.getByRole("button", { name: "Act" }).click();
      await expectOutcome(page, action);
    }
  }

  await page.getByRole("button", { name: "Finish Adventure" }).click();

  await expect(page.getByRole("heading", { name: "Epilogue" })).toBeVisible();
  await expect(page.getByText(EPILOGUE_TEXT)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Adventure Complete!" })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "View the Inkdeep source on GitHub" }),
  ).toBeVisible();
  await expect(page.getByText(OUTCOME_PATTERN)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Finish Adventure" })).toHaveCount(0);

  await page.getByRole("button", { name: "Begin New Adventure" }).click();
  await expect(page.getByRole("heading", { name: "INKDEEP" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Enter the dungeon" })).toBeVisible();
});
