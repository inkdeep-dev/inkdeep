import { expect, type Page } from "@playwright/test";

/**
 * Deterministic values returned by `api/agent/fake.py`.
 *
 * Keep these in sync with the fake model; the tests assert on stable markers
 * only, never on real provider prose.
 */
export const CHARACTER_OPTIONS = [
  "A patient archivist who reads locked books.",
  "A retired duelist with a borrowed sword.",
  "A cheerful smuggler with a haunted map.",
] as const;

export type FakeEncounter = {
  description: string;
  type: "combat" | "text";
  options: readonly string[];
};

/**
 * The fake model cycles one encounter per floor, so a run sees scene variety.
 * Scenario options rotate per call instead; the tests never assert their text.
 */
export const ENCOUNTER_POOL: readonly FakeEncounter[] = [
  {
    description: "A rusted bridge groans above a bottomless chasm.",
    type: "combat",
    options: ["Cross carefully", "Cut the ropes", "Call out"],
  },
  {
    description: "A blind ferryman waits in a boat that has no oars.",
    type: "text",
    options: [],
  },
  {
    description: "Drowned bells begin to toll beneath the flooded stair.",
    type: "text",
    options: [],
  },
  {
    description: "A stone sentinel wakes and blocks the only archway.",
    type: "combat",
    options: ["Duck under its arm", "Shove it back", "Read the runes aloud"],
  },
  {
    description: "A market of mirrors sells back the memories it borrows.",
    type: "text",
    options: [],
  },
  {
    description: "An ash wyrm uncoils from the chimney of a burnt lighthouse.",
    type: "combat",
    options: ["Roll beneath the tail", "Brace the door", "Shout a name it knows"],
  },
];

export function encounterForFloor(floor: number): FakeEncounter {
  return ENCOUNTER_POOL[(floor - 1) % ENCOUNTER_POOL.length];
}

/** Floor one is still the bridge the older specs were written against. */
export const EVENT_DESCRIPTION = ENCOUNTER_POOL[0].description;
export const ENCOUNTER_OPTIONS = ENCOUNTER_POOL[0].options;
export const OUTCOME_PATTERN = /^The hero commits/;
export const EPILOGUE_TEXT = "The hero returns changed, and the road behind is quiet.";

export const GAME_ID_STORAGE_KEY = "inkdeep.gameId";
export const DEFAULT_HERO_NAME = "E2E Hero";
export const DEFAULT_MAX_FLOORS = 10;
export const DEFAULT_MAX_REROLLS = 3;

/** Matches the free-text box on both option and story encounters. */
export function ownActionInput(page: Page) {
  return page.getByPlaceholder(/^Describe (something else you want to try|your action)\.\.\.$/);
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
  // Scenario options rotate per generation call, so only the shape is stable.
  await expect(page.getByRole("heading", { name: "Scenario 3" })).toBeVisible();
  const choose = page.getByRole("button", { name: "Choose This Path" });
  await expect(choose).toHaveCount(3);
  await choose.nth(index).click();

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

/** Asserts the current floor renders the fake's encounter for that floor. */
export async function expectFloor(page: Page, floor: number): Promise<void> {
  const encounter = encounterForFloor(floor);
  await expect(page.getByText(`Floor ${floor} of ${DEFAULT_MAX_FLOORS}`)).toBeVisible();
  await expect(
    page.getByRole("heading", {
      name: encounter.type === "combat" ? "Combat Encounter" : "Story Encounter",
    }),
  ).toBeVisible();
  await expect(page.getByText(encounter.description)).toBeVisible();
}

/**
 * Resolves the current floor with the first suggested action, or with the
 * given free-text action on a story encounter.
 */
export async function resolveFloor(
  page: Page,
  floor: number,
  freeText?: string,
): Promise<void> {
  if (freeText === undefined) {
    await page.getByRole("button", { name: encounterForFloor(floor).options[0] }).click();
  } else {
    await ownActionInput(page).fill(freeText);
    await page.getByRole("button", { name: "Act" }).click();
  }
}

export async function expectOutcome(page: Page, action: string): Promise<void> {
  // The seeded dice decide success; the fake model narrates the verdict and
  // echoes the action.
  await expect(
    page.getByRole("heading", { name: /^(Success|Setback)$/ }),
  ).toBeVisible();
  await expect(page.getByRole("group", { name: /^Dice roll: d20 rolled \d+/ })).toBeVisible();
  const outcome = page.getByText(OUTCOME_PATTERN);
  await expect(outcome).toBeVisible();
  await expect(outcome).toContainText(action);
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
