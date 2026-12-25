import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AdventureScreen, REVEAL_STEP_MS } from "./AdventureScreen";
import type { GameContextType, GameState, Rarity, RollResult } from "../../types/game";

const context = vi.hoisted(() => ({ game: null as unknown }));

vi.mock("../../contexts/GameContext", () => ({
  useGame: () => context.game,
}));

const gameState = (overrides: Partial<GameState> = {}): GameState => ({
  uuid: "3f1b2c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
  mode: "fantasy",
  heroName: "Mira",
  scenarioDescription: "A monastery above the clouds.",
  characterDescription: "A patient archivist.",
  items: [],
  maxRerolls: 3,
  currentRerolls: 3,
  canReroll: false,
  characterOptionSetId: "characters",
  currentFloor: 2,
  maxFloors: 10,
  adventureText: "A rusted bridge groans above a bottomless chasm.",
  encounterType: "combat",
  options: ["Cross carefully", "Cut the ropes", "Call out"],
  isGameComplete: false,
  encounterResolved: false,
  ...overrides,
});

const contextFor = (state: Partial<GameState>): GameContextType => ({
  gameState: gameState(state),
  gameMode: "fantasy",
  currentScreen: "adventure",
  rateLimitedUntil: null,
  quotaNotice: null,
  byok: null,
  byokRemembered: false,
  setByok: vi.fn(),
  setByokRemembered: vi.fn(),
  forgetByok: vi.fn(),
  setGameMode: vi.fn(),
  setCurrentScreen: vi.fn(),
  startGame: vi.fn(),
  setGameState: vi.fn(),
  selectCharacter: vi.fn(),
  makeChoice: vi.fn().mockResolvedValue(true),
  nextFloor: vi.fn().mockResolvedValue(true),
  rerollCheck: vi.fn().mockResolvedValue(true),
  purchaseItem: vi.fn().mockResolvedValue(true),
  useItem: vi.fn().mockResolvedValue(true),
  recentRuns: [],
  continueRun: vi.fn().mockResolvedValue(true),
  forgetRun: vi.fn(),
  startOver: vi.fn(),
});

const renderScreen = (state: Partial<GameState>) => {
  const game = contextFor(state);
  context.game = game;
  render(<AdventureScreen />);
  return game;
};

describe("AdventureScreen rarity badge", () => {
  beforeEach(() => {
    context.game = null;
  });

  it.each([
    ["common", "Common"],
    ["uncommon", "Uncommon"],
    ["rare", "Rare"],
    ["epic", "Epic"],
    ["legendary", "Legendary"],
  ] as [Rarity, string][])("names a %s encounter in text", (rarity, label) => {
    renderScreen({ eventRarity: rarity });

    expect(screen.getByText(label)).toBeVisible();
    expect(document.querySelector(`[data-rarity="${rarity}"]`)).not.toBeNull();
  });

  it("labels the badge as the encounter rarity for assistive technology", () => {
    renderScreen({ eventRarity: "epic" });

    const badge = document.querySelector('[data-rarity="epic"]');

    expect(badge).toHaveTextContent("Encounter rarity:");
    expect(badge).toHaveTextContent("Epic");
  });

  it("omits the badge when the API sends no rarity", () => {
    renderScreen({ eventRarity: null });

    expect(document.querySelector("[data-rarity]")).toBeNull();
  });

  it("omits the badge once the adventure is complete", () => {
    renderScreen({ eventRarity: "legendary", isGameComplete: true });

    expect(document.querySelector("[data-rarity]")).toBeNull();
    expect(screen.getByText("Epilogue")).toBeInTheDocument();
  });

  it("disables shop purchases once the adventure is complete", () => {
    renderScreen({
      isGameComplete: true,
      coins: 20,
      shop: [
        {
          id: "healing-draught",
          name: "Healing Draught",
          description: "A bitter tonic.",
          rarity: "common",
          kind: "treasure",
          price: 10,
          unique: false,
          owned: false,
        },
      ],
    });

    fireEvent.click(screen.getByTestId("shop-trigger"));

    expect(
      screen.getByRole("button", { name: /Buy.*adventure complete/i }),
    ).toBeDisabled();
  });
});

describe("AdventureScreen scene art", () => {
  let created: { onload: (() => void) | null }[] = [];

  class FakeImage {
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    decoding = "";
    #src = "";

    get src() {
      return this.#src;
    }

    set src(value: string) {
      this.#src = value;
      created.push(this);
    }
  }

  beforeEach(() => {
    context.game = null;
    created = [];
    vi.stubGlobal("Image", FakeImage);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("frames the scene in the header on mobile and keeps the backdrop on desktop", () => {
    renderScreen({
      encounterImageUrl: "/images/scenes/bridge.webp",
      encounterImageAlt: "A rusted bridge",
    });

    act(() => created.forEach((image) => image.onload?.()));

    expect(
      screen.getAllByRole("img", { name: "A rusted bridge" }),
    ).toHaveLength(2);
    const inline = document.querySelector('[data-variant="inline"]');
    const backdrop = document.querySelector('[data-variant="backdrop"]');
    expect(inline).toHaveClass("lg:hidden");
    expect(inline?.querySelector("img")).toHaveAttribute(
      "src",
      "/images/scenes/bridge.webp",
    );
    expect(backdrop).toHaveClass("hidden", "lg:block");
  });
});

describe("AdventureScreen missing scene art", () => {
  beforeEach(() => {
    context.game = null;
  });

  const requestUrl =
    "https://github.com/inkdeep-dev/assets/issues/new?title=Encounter+scene";

  it("links to the prefilled GitHub form when no scene matched", () => {
    renderScreen({
      encounterImageUrl: null,
      encounterImageRequestUrl: requestUrl,
    });

    const link = screen.getByRole("link", {
      name: /No art for this scene yet/,
    });

    expect(link).toHaveAttribute("href", requestUrl);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("hides the request once a scene image matched", () => {
    renderScreen({
      encounterImageUrl: "/images/scenes/bridge.webp",
      encounterImageRequestUrl: requestUrl,
    });

    expect(
      screen.queryByRole("link", { name: /No art for this scene yet/ })
    ).toBeNull();
  });

  it("hides the request when the API sends none", () => {
    renderScreen({ encounterImageUrl: null, encounterImageRequestUrl: null });

    expect(
      screen.queryByRole("link", { name: /No art for this scene yet/ })
    ).toBeNull();
  });

  it("hides the request in the epilogue", () => {
    renderScreen({
      isGameComplete: true,
      encounterImageRequestUrl: requestUrl,
    });

    expect(
      screen.queryByRole("link", { name: /No art for this scene yet/ })
    ).toBeNull();
  });
});

const statBlock = {
  strength: 8,
  dexterity: 15,
  constitution: 13,
  intelligence: 14,
  wisdom: 10,
  charisma: 12,
};

describe("AdventureScreen hero sheet", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("keeps ability scores behind a collapsed toggle by default", () => {
    renderScreen({ stats: statBlock });

    const toggle = screen.getByRole("button", { name: /Hero sheet/ });

    expect(toggle).toHaveAttribute("aria-expanded", "false");
    const panel = document.getElementById(toggle.getAttribute("aria-controls")!);
    expect(panel).not.toBeNull();
    expect(panel).toHaveClass("hidden");
  });

  it("reveals the scores with labelled roll bonuses when activated", () => {
    renderScreen({ stats: statBlock });
    const toggle = screen.getByRole("button", { name: /Hero sheet/ });
    const panel = document.getElementById(toggle.getAttribute("aria-controls")!);

    fireEvent.click(toggle);

    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(panel).toHaveClass("block");
    expect(panel).not.toHaveClass("hidden");
    expect(screen.getByLabelText("Ability scores")).toHaveTextContent("d20 +2");
    expect(screen.getByLabelText("Ability scores")).toHaveTextContent("d20 −1");
  });

  it("keeps the hero summary in the sidebar above the sheet", () => {
    renderScreen({ stats: statBlock });

    const sidebar = screen.getByRole("complementary", { name: "Hero sheet" });
    const summary = screen.getByLabelText("Your hero");
    const toggle = screen.getByRole("button", { name: /Hero sheet/ });

    expect(sidebar).toContainElement(summary);
    expect(summary).toHaveTextContent("A patient archivist.");
    expect(summary.compareDocumentPosition(toggle)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  });

  it("omits the ability section before a hero is chosen", () => {
    renderScreen({ stats: null });

    expect(screen.getByRole("button", { name: /Hero sheet/ })).toBeInTheDocument();
    expect(screen.queryByLabelText("Ability scores")).toBeNull();
  });

  it("offers the rules reference from the hero sheet", () => {
    renderScreen({ stats: statBlock });

    expect(
      screen.getByRole("button", { name: "How checks work" }),
    ).toBeInTheDocument();
  });

  it("confirms the active content boundaries in the hero sidebar", () => {
    renderScreen({
      boundaries: {
        tone: "family-friendly",
        optOuts: ["horror", "romance"],
        custom: "no spiders",
      },
    });

    expect(screen.getByTestId("content-boundaries")).toHaveTextContent(
      "Tone: Family-friendly · Avoiding: horror, romance · Note: no spiders",
    );
  });

  it("lists carried items in the same panel", () => {
    renderScreen({
      stats: statBlock,
      items: [
        {
          id: "item-1",
          name: "Rusted Key",
          description: "Cold iron.",
          rarity: "rare",
          kind: "tool",
        },
      ],
    });

    expect(screen.getByText("Inventory (1)")).toBeInTheDocument();
    expect(screen.getByText("Rusted Key")).toBeInTheDocument();
  });

  it("tags each suggested option with the ability it checks", () => {
    renderScreen({
      stats: statBlock,
      optionStats: ["dexterity", "strength", null],
    });

    const buttons = screen.getAllByRole("button");
    const tags = document.querySelectorAll("[data-stat]");

    expect(buttons.length).toBeGreaterThanOrEqual(3);
    expect(Array.from(tags).map((tag) => tag.getAttribute("data-stat"))).toEqual([
      "dexterity",
      "strength",
    ]);
    // The chip names the ability in text, not just by colour.
    expect(tags[0]).toHaveTextContent("Dexterity");
    expect(tags[1]).toHaveTextContent("Strength");
  });

  it("leaves free-form options untagged", () => {
    renderScreen({ stats: statBlock, optionStats: [] });

    expect(document.querySelector("[data-stat]")).toBeNull();
  });
});

describe("AdventureScreen action feedback", () => {
  beforeEach(() => {
    context.game = null;
  });

  it.each([
    [1, ["grid-cols-1"]],
    [2, ["grid-cols-1", "sm:grid-cols-2"]],
    [3, ["grid-cols-1", "sm:grid-cols-2", "xl:grid-cols-3"]],
    [4, ["grid-cols-1", "sm:grid-cols-2"]],
  ])("lays out %i suggested actions without a lone full-width card", (count, expected) => {
    renderScreen({
      options: Array.from({ length: count }, (_, index) => `Option ${index + 1}`),
    });

    expect(screen.getByTestId("action-grid")).toHaveClass(...expected);
    expect(screen.getByTestId("action-grid")).not.toHaveClass("sm:col-span-2");
  });

  it("marks the clicked suggestion as resolving until the choice settles", async () => {
    let settle: (succeeded: boolean) => void = () => {};
    const game = renderScreen({});
    game.makeChoice = vi.fn(
      () =>
        new Promise<boolean>((resolve) => {
          settle = resolve;
        })
    );

    const clicked = screen.getByRole("button", { name: /Cross carefully/ });
    fireEvent.click(clicked);

    expect(clicked).toHaveAttribute("aria-busy", "true");
    expect(clicked).toHaveTextContent("Resolving…");
    expect(screen.getByRole("button", { name: /Cut the ropes/ })).toBeDisabled();

    await act(async () => {
      settle(true);
    });

    expect(clicked).not.toHaveAttribute("aria-busy");
    expect(clicked).not.toHaveTextContent("Resolving…");
    expect(screen.getByRole("button", { name: /Cut the ropes/ })).toBeEnabled();
  });
});

describe("AdventureScreen coin balance", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("shows the player's coins in the top row next to Start over", () => {
    renderScreen({ coins: 42 });

    const indicator = screen.getByTestId("coin-indicator");

    expect(indicator).toHaveTextContent("42");
    expect(indicator.compareDocumentPosition(screen.getByRole("button", { name: "Start over" }))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING
    );
  });

  it("treats a missing balance as zero", () => {
    renderScreen({});

    expect(screen.getByTestId("coin-count")).toHaveTextContent("0");
  });
});

describe("AdventureScreen health", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("shows the hero's remaining health as text", () => {
    renderScreen({ health: 4, maxHealth: 6 });

    const indicator = screen.getByTestId("health-indicator");

    expect(screen.getByTestId("health-value")).toHaveTextContent("4");
    expect(screen.getByTestId("health-max")).toHaveTextContent("6");
    expect(indicator).toHaveAccessibleName("Health 4 of 6");
  });

  it("keeps the health indicator next to the coin balance", () => {
    renderScreen({ coins: 7, health: 3, maxHealth: 6 });

    const coins = screen.getByTestId("coin-indicator");
    const health = screen.getByTestId("health-indicator");

    expect(coins.compareDocumentPosition(health)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(health.compareDocumentPosition(screen.getByRole("button", { name: "Start over" }))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING
    );
  });
});

describe("AdventureScreen flair and flourishes", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("shows the flair score, its legend title, and charged flourishes", () => {
    renderScreen({
      flair: 12,
      maxFlair: 30,
      flairPerFlourish: 12,
      flourishes: 1,
      maxFlourishes: 2,
    });

    const rail = screen.getByRole("complementary", {
      name: "Flair and flourishes",
    });

    expect(rail).toHaveTextContent("The Flourishing Hero");
    expect(rail).toHaveTextContent("12 / 30");
    expect(screen.getByRole("progressbar", { name: "Flair" })).toHaveAttribute(
      "aria-valuenow",
      "12",
    );
    expect(screen.getAllByTestId("flourish-pip")).toHaveLength(2);
  });

  it("spends a readied flourish with the next action", async () => {
    const game = renderScreen({
      options: ["Cross carefully"],
      flourishes: 1,
      maxFlourishes: 2,
    });

    fireEvent.click(screen.getByRole("button", { name: "Ready a Flourish" }));

    expect(
      screen.getByRole("button", { name: "Flourish armed" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(
      screen.getByText(
        "Flourish armed — this action rolls 2d20 and keeps the best.",
      ),
    ).toHaveAttribute("role", "status");

    fireEvent.click(screen.getByRole("button", { name: /Cross carefully/ }));

    await act(async () => {});

    expect(game.makeChoice).toHaveBeenCalledWith("Cross carefully", true);
    expect(
      screen.getByRole("button", { name: "Ready a Flourish" }),
    ).toBeInTheDocument();
  });

  it("cannot arm a flourish without a charge", () => {
    renderScreen({ flourishes: 0 });

    expect(
      screen.getByRole("button", { name: "No Flourish ready" }),
    ).toBeDisabled();
  });

  it("shows the earned legend title in the epilogue", () => {
    renderScreen({
      isGameComplete: true,
      epilogueTitle: "The Unbound Improviser",
      flair: 24,
    });

    expect(screen.getByTestId("epilogue-title")).toHaveTextContent(
      "The Unbound Improviser",
    );
  });
});

describe("AdventureScreen outcome damage", () => {
  beforeEach(() => {
    context.game = null;
  });

  const resolved = (overrides: Partial<GameState> = {}) =>
    renderScreen({
      encounterResolved: true,
      options: [],
      lastOutcome: "The bridge gives way beneath you.",
      lastChoice: "Cross carefully",
      ...overrides,
    });

  it("reports the health a setback cost", () => {
    resolved({ lastOutcomeSuccess: false, lastDamage: 2 });

    expect(screen.getByRole("heading", { name: "Setback" })).toBeVisible();
    expect(screen.getByText("Lost 2 health.")).toBeVisible();
  });

  it("stays quiet when a success costs nothing", () => {
    resolved({ lastOutcomeSuccess: true, lastDamage: 0 });

    expect(screen.getByRole("heading", { name: "Success" })).toBeVisible();
    expect(screen.queryByText(/^Lost \d+ health\.$/)).toBeNull();
  });

  it("stays quiet when the snapshot has no damage figure", () => {
    resolved({ lastOutcomeSuccess: false, lastDamage: null });

    expect(screen.queryByText(/^Lost \d+ health\.$/)).toBeNull();
  });
});

const roll = (die: number, success = false): RollResult => ({
  die,
  modifier: 3,
  total: die + 3,
  dc: 15,
  success,
  critical: false,
  stat: "dexterity",
  improvisation: 0,
  rolls: [die],
  flourish: false,
  note: "",
});

describe("AdventureScreen check rerolls", () => {
  beforeEach(() => {
    context.game = null;
  });

  const failed = (overrides: Partial<GameState> = {}) =>
    renderScreen({
      encounterResolved: true,
      options: [],
      lastOutcome: "The bridge gives way beneath you.",
      lastChoice: "Cross carefully",
      lastOutcomeSuccess: false,
      lastRoll: roll(4),
      canReroll: true,
      currentRerolls: 1,
      ...overrides,
    });

  it("offers a reroll next to the failed roll with the remaining count", () => {
    failed();

    expect(screen.getByTestId("reroll-check-button")).toHaveTextContent("Reroll this check");
    expect(screen.getByTestId("reroll-indicator")).toHaveAttribute(
      "aria-label",
      "Rerolls remaining: 2 of 3",
    );
    expect(screen.getByTestId("rerolls-remaining")).toHaveTextContent("2");
  });

  it("keeps the remaining rerolls in the HUD before a check fails", () => {
    renderScreen({ currentRerolls: 1, encounterResolved: false });

    expect(screen.getByTestId("reroll-indicator")).toHaveAttribute(
      "aria-label",
      "Rerolls remaining: 2 of 3",
    );
  });

  it("rerolls the failed check", async () => {
    const game = failed();

    fireEvent.click(screen.getByTestId("reroll-check-button"));

    await waitFor(() => expect(game.rerollCheck).toHaveBeenCalledTimes(1));
    // The spend animation starts only after the server confirms the reroll.
    await waitFor(() => expect(screen.getByTestId("reroll-spark")).toBeInTheDocument());
    expect(screen.getByTestId("reroll-minus-one")).toBeInTheDocument();
  });

  it("shows the discarded die after a reroll", () => {
    failed({ rerolledFrom: roll(4), lastRoll: roll(17) });

    expect(screen.getByTestId("roll-rerolled")).toHaveTextContent("Rerolled: 4 → 17");
  });

  it("hides the reroll when the server has not offered one", () => {
    failed({ canReroll: false, currentRerolls: 3 });

    expect(screen.queryByTestId("reroll-check-button")).toBeNull();
    expect(screen.getByTestId("reroll-indicator")).toHaveAttribute(
      "aria-label",
      "Rerolls remaining: 0 of 3",
    );
  });

  it("hides Continue while a fatal check can still be rerolled", () => {
    failed({ health: 0, maxHealth: 6, isGameOver: true });

    expect(screen.queryByRole("button", { name: /Continue to Next Floor/ })).toBeNull();
    expect(screen.getByTestId("reroll-check-button")).toBeVisible();
  });
});

describe("AdventureScreen resource feedback", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("floats health, coin, and Flair changes after the server state updates", async () => {
    const first = contextFor({
      health: 19,
      maxHealth: 19,
      coins: 2,
      flair: 2,
      flourishes: 0,
    });
    context.game = first;
    const view = render(<AdventureScreen />);

    context.game = {
      ...first,
      gameState: {
        ...first.gameState!,
        health: 18,
        coins: 4,
        flair: 4,
        flourishes: 1,
      },
    };
    view.rerender(<AdventureScreen />);

    await waitFor(() => {
      expect(screen.getByTestId("health-delta")).toHaveTextContent("−1");
      expect(screen.getByTestId("coin-delta")).toHaveTextContent("+2");
      expect(screen.getByTestId("flair-gain")).toHaveTextContent("+2");
    });
    expect(screen.getAllByTestId("flourish-pip")[0]).toHaveClass("flair-pip-earned");
  });

  it("does not animate the first observed state", () => {
    context.game = contextFor({ health: 19, coins: 2, flair: 2 });
    render(<AdventureScreen />);

    expect(screen.queryByTestId("health-delta")).toBeNull();
    expect(screen.queryByTestId("coin-delta")).toBeNull();
    expect(screen.queryByTestId("flair-gain")).toBeNull();
  });
});

describe("AdventureScreen staged reveal", () => {
  beforeEach(() => {
    context.game = null;
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  const transitionTo = (overrides: Partial<GameState> = {}) => {
    const initial = contextFor({});
    context.game = initial;
    const view = render(<AdventureScreen />);
    const next = {
      ...initial,
      gameState: {
        ...initial.gameState!,
        encounterResolved: true,
        options: [],
        lastChoice: "Cross carefully",
        lastOutcome: "The door opens.",
        lastOutcomeSuccess: true,
        lastRoll: roll(17, true),
        lastDamage: 0,
        ...overrides,
      },
    };
    context.game = next;
    view.rerender(<AdventureScreen />);
    return { game: next, view };
  };

  it("reveals the roll receipt before the outcome", () => {
    vi.useFakeTimers();
    transitionTo();

    const group = screen.getByRole("group", { name: /Dice roll/ });
    expect(within(group).getByText("17")).toBeInTheDocument();
    expect(within(group).queryByText(/d20 17/)).toBeNull();
    expect(within(group).queryByTestId("roll-verdict")).toBeNull();
    expect(screen.queryByText("The door opens.")).toBeNull();
    expect(screen.queryByRole("heading", { name: "Success" })).toBeNull();

    act(() => vi.advanceTimersByTime(REVEAL_STEP_MS));
    expect(within(group).getByText("d20 17 +3 = 20 vs DC 15")).toBeInTheDocument();
    expect(within(group).queryByTestId("roll-verdict")).toBeNull();

    act(() => vi.advanceTimersByTime(REVEAL_STEP_MS));
    expect(within(group).getByTestId("roll-verdict")).toHaveTextContent("Success");
    expect(screen.queryByText("The door opens.")).toBeNull();

    act(() => vi.advanceTimersByTime(REVEAL_STEP_MS));
    expect(screen.getByRole("heading", { name: "Success" })).toBeVisible();
    expect(screen.getByText("The door opens.")).toBeVisible();
    expect(screen.getByTestId("outcome-announcement")).toHaveTextContent(
      "Success. The door opens.",
    );
    expect(screen.getByRole("button", { name: /Continue to Next Floor/ })).toBeEnabled();
  });

  it("reveals the discarded die before the replacement on a reroll", () => {
    vi.useFakeTimers();
    const failed = transitionTo({
      lastOutcomeSuccess: false,
      lastRoll: roll(4, false),
      canReroll: true,
      currentRerolls: 0,
    });
    context.game = {
      ...failed.game,
      gameState: {
        ...failed.game.gameState!,
        lastOutcomeSuccess: true,
        lastRoll: roll(17, true),
        rerolledFrom: roll(4, false),
        canReroll: false,
        currentRerolls: 1,
      },
    };
    failed.view.rerender(<AdventureScreen />);

    const group = screen.getByRole("group", { name: /Dice roll/ });
    expect(within(group).getByTestId("discarded-die")).toHaveTextContent("Discarded die: 4");
    expect(within(group).queryByText(/d20 17/)).toBeNull();

    act(() => vi.advanceTimersByTime(REVEAL_STEP_MS));
    act(() => vi.advanceTimersByTime(REVEAL_STEP_MS));
    expect(within(group).getByTestId("roll-rerolled")).toHaveTextContent("Rerolled: 4 → 17");
  });

  it("skips the staged reveal on a keypress without sending a duplicate request", () => {
    vi.useFakeTimers();
    const { game } = transitionTo();

    expect(screen.queryByText("The door opens.")).toBeNull();
    fireEvent.keyDown(window, { key: "Enter" });

    expect(screen.getByText("The door opens.")).toBeVisible();
    expect(game.makeChoice).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(REVEAL_STEP_MS * 4));
    expect(screen.getByText("The door opens.")).toBeVisible();
  });

  it("skips the staged reveal under reduced motion", () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn().mockReturnValue({
        matches: true,
        media: "(prefers-reduced-motion: reduce)",
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        addListener: vi.fn(),
        removeListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }),
    );

    transitionTo();

    expect(screen.getByText("The door opens.")).toBeVisible();
    expect(screen.getByRole("heading", { name: "Success" })).toBeVisible();
  });
});

describe("AdventureScreen quota recovery", () => {
  beforeEach(() => {
    context.game = null;
  });

  it("shows quota exhaustion and a personal-key form instead of a countdown", () => {
    const message =
      "Your daily model-call budget has been exhausted. Try again tomorrow.";
    context.game = {
      ...contextFor({}),
      quotaNotice: { scope: "daily-ip", message, recoverable: true },
    };
    render(<AdventureScreen />);

    expect(screen.getByText(message)).toBeInTheDocument();
    expect(screen.getByText("Use your own key to keep playing.")).toBeInTheDocument();
    expect(screen.getByLabelText("OpenAI key")).toBeInTheDocument();
    expect(screen.queryByText(/Try again in/)).toBeNull();
  });

  it("blocks continuing while a quota notice is active", () => {
    context.game = {
      ...contextFor({ encounterResolved: true }),
      quotaNotice: {
        scope: "daily-ip",
        message: "Your daily model-call budget has been exhausted. Try again tomorrow.",
        recoverable: true,
      },
    };
    render(<AdventureScreen />);

    expect(
      screen.getByRole("button", { name: /Continue to Next Floor/i })
    ).toBeDisabled();
  });
});
