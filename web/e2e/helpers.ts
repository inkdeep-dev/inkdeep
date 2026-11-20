import { expect, type Page } from "@playwright/test";

/**
 * Deterministic values returned by `api/agent/fake.py`.
 *
 * Keep these in sync with the fake model; the tests assert on stable markers
 * only, never on real provider prose.
 */
export const SCENARIO_OPTIONS = [
  "A silent monastery above the clouds.",
  "A drowned city beneath a red moon.",
  "A moving fortress in the desert.",
] as const;

export const CHARACTER_OPTIONS = [
  "A patient archivist who reads locked books.",
  "A retired duelist with a borrowed sword.",
  "A cheerful smuggler with a haunted map.",
] as const;

export const EVENT_DESCRIPTION = "A rusted bridge groans above a bottomless chasm.";
export const ENCOUNTER_OPTIONS = ["Cross carefully", "Cut the ropes", "Call out"] as const;
export const OUTCOME_TEXT = "The bridge holds, but something answers from below.";
export const EPILOGUE_TEXT = "The hero returns changed, and the road behind is quiet.";

export const GAME_ID_STORAGE_KEY = "inkdeep.gameId";
export const DEFAULT_HERO_NAME = "E2E Hero";
export const DEFAULT_MAX_FLOORS = 10;
export const DEFAULT_MAX_REROLLS = 3;

export function ownActionInput(page: Page) {
  return page.getByPlaceholder("Describe something else you want to try...");
}

/**
 * The reroll counter next to the reroll button.
 *
 * Anchored so it does not also match the reroll toast description.
 */
export function rerollsRemaining(page: Page, count: number) {
  const plural = count === 1 ? "reroll" : "rerolls";
  return page.getByText(new RegExp(`^${count} ${plural} remaining$`));
}

export async function gameIdFromSession(page: Page): Promise<string> {
  const uuid = await page.evaluate(
    (key) => window.sessionStorage.getItem(key),
    GAME_ID_STORAGE_KEY,
  );
  expect(uuid, "the game id is stored in session storage").toMatch(
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i,
  );
  return uuid as string;
}

/** Landing -> setup -> scenario screen. Returns the created game id. */
export async function createGame(
  page: Page,
  heroName: string = DEFAULT_HERO_NAME,
): Promise<string> {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "INKDEEP" })).toBeVisible();
  await page.getByRole("button", { name: "Start Your Adventure" }).click();

  await expect(page.getByRole("heading", { name: "Prepare Your Journey" })).toBeVisible();
  await page.getByLabel("Hero Name").fill(heroName);
  await page.getByRole("button", { name: "Embark on Adventure" }).click();

  await expect(page.getByRole("heading", { name: "Choose Your Destiny" })).toBeVisible();
  return gameIdFromSession(page);
}

export async function chooseScenario(page: Page, index = 0): Promise<void> {
  await expect(page.getByText(SCENARIO_OPTIONS[index])).toBeVisible();
  await page.getByRole("button", { name: "Choose This Path" }).nth(index).click();

  await expect(page.getByRole("heading", { name: "Choose Your Hero" })).toBeVisible();
}

export async function chooseCharacter(
  page: Page,
  index = 0,
  heroName: string = DEFAULT_HERO_NAME,
): Promise<void> {
  await expect(page.getByText(CHARACTER_OPTIONS[index])).toBeVisible();
  await page.getByRole("button", { name: "Become This Hero" }).nth(index).click();

  await expect(page.getByRole("heading", { name: `${heroName}'s Adventure` })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Suggested actions:" })).toBeVisible();
  await expect(page.getByText(EVENT_DESCRIPTION)).toBeVisible();
  // The service draws the rarity, so the test only checks that a known label shows.
  await expect(page.locator("[data-rarity]")).toHaveText(
    /Encounter rarity: (Common|Uncommon|Rare|Epic|Legendary)/,
  );
}

/** Plays the landing screen up to the first unresolved encounter. */
export async function reachEncounter(
  page: Page,
  heroName: string = DEFAULT_HERO_NAME,
): Promise<string> {
  const uuid = await createGame(page, heroName);
  await chooseScenario(page, 0);
  await chooseCharacter(page, 0, heroName);
  return uuid;
}

export async function expectOutcome(page: Page): Promise<void> {
  // The seeded dice decide success; the fake model only narrates it.
  await expect(
    page.getByRole("heading", { name: /^(Success|Setback)$/ }),
  ).toBeVisible();
  await expect(page.getByRole("group", { name: /^Dice roll: d20 rolled \d+/ })).toBeVisible();
  await expect(page.getByText(OUTCOME_TEXT)).toBeVisible();
  for (const option of ENCOUNTER_OPTIONS) {
    await expect(page.getByRole("button", { name: option })).toHaveCount(0);
  }
}

export async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  await expect
    .poll(async () =>
      page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      ),
    )
    .toBeLessThanOrEqual(0);
}
