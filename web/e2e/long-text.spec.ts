import { expect, test, type Page } from "@playwright/test";

import { createGame, expectNoHorizontalOverflow } from "./helpers";

const LONG_WORD = "Incomprehensibly".padEnd(180, "x");
const LONG_PROSE =
  `${LONG_WORD} ${"The corridor folds back on itself and the walls refuse to end. ".repeat(8)}`.trim();
const LONG_HERO_NAME = "Bartholomew von Longname III";
const GAME_ID = "11111111-1111-4111-8111-111111111111";

function state(overrides: Record<string, unknown>) {
  return {
    uuid: GAME_ID,
    mode: "fantasy",
    heroName: LONG_HERO_NAME,
    scenarioDescription: "",
    characterDescription: "",
    maxRerolls: 3,
    currentRerolls: 0,
    scenarioOptionSetId: "scenario-option-set",
    characterOptionSetId: "",
    scenarios: [] as string[],
    characters: [] as string[],
    currentFloor: 0,
    maxFloors: 10,
    ...overrides,
  };
}

const scenarioState = state({
  scenarios: [LONG_PROSE, `${LONG_PROSE} (second)`, `${LONG_PROSE} (third)`],
});

const characterState = state({
  scenarioDescription: LONG_PROSE,
  characterOptionSetId: "character-option-set",
  characters: [LONG_PROSE, `${LONG_PROSE} (second)`, `${LONG_PROSE} (third)`],
});

const adventureState = state({
  scenarioDescription: LONG_PROSE,
  characterDescription: LONG_PROSE,
  characterOptionSetId: "character-option-set",
  currentFloor: 1,
  adventureText: LONG_PROSE,
  encounterType: "combat",
  options: [LONG_PROSE, `${LONG_PROSE} (second)`, `${LONG_PROSE} (third)`],
  isGameComplete: false,
  encounterResolved: false,
});

/** Renders unstyled long fixtures through every card screen. */
async function walkLongTextScreens(page: Page) {
  await page.route("**/api/games", (route) =>
    route.fulfill({ status: 201, json: scenarioState }),
  );
  await page.route("**/api/games/*/select-scenario", (route) =>
    route.fulfill({ json: characterState }),
  );
  await page.route("**/api/games/*/select-character", (route) =>
    route.fulfill({ json: adventureState }),
  );

  await createGame(page, LONG_HERO_NAME);
  await expect(page.getByText(LONG_PROSE, { exact: true })).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await page.getByRole("button", { name: "Choose This Path" }).first().click();
  await expect(page.getByRole("heading", { name: "Choose Your Hero" })).toBeVisible();
  await expect(page.getByText(LONG_PROSE, { exact: true }).first()).toBeVisible();
  await expectNoHorizontalOverflow(page);

  await page.getByRole("button", { name: "Become This Hero" }).first().click();
  await expect(page.getByRole("heading", { name: "Combat Encounter" })).toBeVisible();
  await expect(page.getByText(LONG_PROSE, { exact: true }).first()).toBeVisible();
  await expectNoHorizontalOverflow(page);
}

test("long option and description text does not overflow on desktop", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await walkLongTextScreens(page);
});

test("long option and description text does not overflow on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await walkLongTextScreens(page);
});
