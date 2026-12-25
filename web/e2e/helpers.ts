import { expect, type Page } from "@playwright/test";

/**
 * Stable markers the tests assert on, never real provider prose. Encounters
 * come from the deterministic fake model; hero options come from the classic
 * archetype pool in `api/game/archetypes.py`.
 */
export const HERO_TITLE_PATTERN = /^(Rogue|Sellsword|Knight|Ranger|Cleric|Wizard|Barbarian|Bard)$/;

export type FakeEncounter = {
  description: string;
  type: "combat" | "text";
  options: readonly string[];
  answer?: string;
};

/**
 * The fake model gives every floor through 15 its own encounter, so a full run
 * sees scene variety and never repeats a floor.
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
  {
    description:
      "A rust-skinned scavenger the size of a pony drags itself from a collapsed wall, its hide a patchwork of old armor plates it has eaten and never digested. It smells your dented mail and decides, with a wet clicking growl, that you are the freshest meal in the Undermarch.",
    type: "combat",
    options: ["Duck under its claws", "Strike the plate seams", "Pry the wall loose"],
  },
  {
    description:
      "The stair spills onto a flooded landing where a cracked bronze bell hangs from a single rusted chain, and as your lantern light touches the water, something beneath it knocks the bell once — politely, deliberately, like a host announcing a guest.",
    type: "text",
    options: [],
  },
  {
    description:
      "The corridor ends at a door swollen with damp, its iron lock orange with rust and stubborn with age. A faint scratching sounds from the other side, as if something small is waiting.",
    type: "text",
    options: [],
  },
  {
    description:
      "A sheet of pale cellar-bats peels loose from the ceiling, chittering as they spiral toward your lantern. The corridor narrows to a choke of fallen stone, and there is no path but through them.",
    type: "combat",
    options: ["Shield the lantern", "Duck through the choke", "Swing at the swarm"],
  },
  {
    description:
      "A loose flagstone clicks under your boot, and a cloud of chalky dust hisses from a hairline crack—an old trap, half-dead but still hungry. The corridor ahead waits, its rusted mechanism ticking like a slow heartbeat.",
    type: "text",
    options: [],
  },
  {
    description:
      "A thin, keening whine threads through the corridor ahead, and you find a young cave fox twisting in a rusted wire snare staked to the stone, its eyes bright with panic and its ribs showing. The wire is old but cruelly tight, and somewhere deeper in the dark, something has already noticed the noise.",
    type: "text",
    options: [],
  },
  {
    description:
      "A cracked stone seal splits open in the floor, releasing a hissing cloud of pale spores that drift toward your torchlight with unsettling purpose. Somewhere beneath the dust, a low chittering suggests the swarm has a keeper.",
    type: "combat",
    options: ["Hold your breath", "Seal the crack", "Fan the spores aside"],
  },
  {
    description:
      "A pair of gaunt, wall-clawed rats burst from a crack in the masonry, drawn by the smell of your rations — and behind them, a half-collapsed beam sags across the only stair down.",
    type: "combat",
    options: ["Brace the beam", "Slip past the rats", "Shout down the stair"],
  },
  {
    description:
      "A shallow flood has swallowed the corridor ahead, its black water pricked by dripping echoes and crossed by a single line of fresh, cloven tracks. The slick stones beneath promise a cold, clumsy fall if you misread the current.",
    type: "text",
    options: [],
  },
];

// With the pinned e2e seed (160), floors 6 and 12 carry the riddle cue.
const RIDDLE_FLOORS: ReadonlyMap<number, FakeEncounter> = new Map<number, FakeEncounter>([
  [
    6,
    {
      description:
        'A slate tablet stands beside a narrow door, its frame warm to the touch. The tablet reads: "Feed me and I grow, pour water on me and I die. What am I?" A small iron striker hangs on a chain below the tablet.',
      type: "text",
      options: [],
      answer: "fire",
    },
  ],
  [
    12,
    {
      description:
        'A brass dial waits under a glass dome on a basalt pillar. Scratched into the base is the question: "The more of me you take, the more you leave behind. What am I?" A small brass pin lies beside the dial.',
      type: "text",
      options: [],
      answer: "footsteps",
    },
  ],
]);

export function encounterForFloor(floor: number): FakeEncounter {
  return (
    RIDDLE_FLOORS.get(floor) ??
    ENCOUNTER_POOL[(floor - 1) % ENCOUNTER_POOL.length]
  );
}

/** Floor one is still the bridge the older specs were written against. */
export const EVENT_DESCRIPTION = ENCOUNTER_POOL[0].description;
export const ENCOUNTER_OPTIONS = ENCOUNTER_POOL[0].options;
export const OUTCOME_PATTERN = /^The hero commits/;
export const EPILOGUE_TEXT = "The hero returns changed, and the road behind is quiet.";

export const GAME_ID_STORAGE_KEY = "inkdeep.gameId";
export const DEFAULT_HERO_NAME = "E2E Hero";
export const DEFAULT_MAX_FLOORS = 15;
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
  return page.locator(`[data-testid="reroll-indicator"][data-remaining="${count}"]`);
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

/** Landing -> setup -> hero choice. Returns the created game id. */
export async function createGame(
  page: Page,
  heroName: string = DEFAULT_HERO_NAME,
): Promise<string> {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "INKDEEP" })).toBeVisible();
  await page.getByRole("button", { name: "Enter the dungeon" }).click();

  await expect(page.getByRole("heading", { name: "Prepare Your Journey" })).toBeVisible();
  await page.getByLabel("Hero Name").fill(heroName);
  await page.getByRole("button", { name: "Embark on Adventure" }).click();

  await expect(page.getByRole("heading", { name: "Choose Your Hero" })).toBeVisible();
  return gameIdFromSession(page);
}

export async function chooseCharacter(
  page: Page,
  index = 0,
  heroName: string = DEFAULT_HERO_NAME,
): Promise<void> {
  // The archetype draw is seeded, so only the option shape is stable.
  const become = page.getByRole("button", { name: "Become This Hero" });
  await expect(become).toHaveCount(3);
  await expect(page.getByRole("heading", { name: HERO_TITLE_PATTERN }).nth(index)).toBeVisible();
  await become.nth(index).click();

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
