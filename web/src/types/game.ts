
export type GameMode = 'fantasy' | 'fun';

export type Rarity = 'common' | 'uncommon' | 'rare' | 'epic' | 'legendary';

export type ItemKind = 'tool' | 'weapon' | 'scroll' | 'treasure';

export type Stat =
  | 'strength'
  | 'dexterity'
  | 'constitution'
  | 'intelligence'
  | 'wisdom'
  | 'charisma';

export type Stats = Record<Stat, number>;

export interface ItemEffect {
  kind: 'heal';
  amount: number;
}

export interface Item {
  id: string;
  name: string;
  description: string;
  rarity: Rarity;
  kind: ItemKind;
  /** True when the server can apply this item's effect. */
  usable?: boolean;
  effect?: ItemEffect | null;
}

export interface ShopItem {
  id: string;
  name: string;
  description: string;
  rarity: Rarity;
  kind: ItemKind;
  price: number;
  unique: boolean;
  owned: boolean;
}

export type ContentTone = 'family-friendly' | 'standard' | 'dark';
export type ContentOptOut = 'graphic-violence' | 'horror' | 'romance';

export interface ContentBoundaries {
  tone: ContentTone;
  optOuts: ContentOptOut[];
  custom: string;
}

export interface GameOptions {
  mode: GameMode;
  heroName: string;
  boundaries?: ContentBoundaries;
}

/** Providers the Inkdeep API will proxy a caller-supplied key to. */
export type ProviderId = 'openai' | 'groq' | 'gemini';

/**
 * A bring-your-own-key credential. It stays in memory unless the player opts
 * into session storage for this tab; it is never written to localStorage.
 */
export interface ByokSettings {
  provider: ProviderId;
  supplied: string;
  /** Empty means the provider's default model. */
  model: string;
}

/** Advisory quota from the model provider's last response, shared org-wide. */
export interface ProviderBudget {
  remainingRequests: number | null;
  limitRequests: number | null;
  resetRequests: string | null;
  remainingTokens: number | null;
  /** A rough server-configured estimate of full runs; not a quota. */
  estimatedRuns: number | null;
}

export interface BudgetByok {
  /** True when the server has no shared model arrangement. */
  required: boolean;
  /** False when the installation ignores personal keys, such as a local model. */
  accepted: boolean;
}

export interface Budget {
  enabled: boolean;
  /** True when the server has a shared, operator, or local model. */
  configured: boolean;
  /** True when a daily call or token limit is enforced. */
  capped: boolean;
  byok: BudgetByok;
  source: 'server' | 'provider' | 'both';
  limit: number;
  used: number;
  remaining: number | null;
  resetsAt: number;
  provider: ProviderBudget | null;
  tokens: TokenBudget;
}

/**
 * The process-wide token backstop. It is enforced by the limiter but never
 * shown as the demo budget: the provider's request headers are the day's
 * allowance, while its token header is per minute.
 */
export interface TokenBudget {
  enabled: boolean;
  limit: number;
  used: number;
  remaining: number | null;
}

export interface RollResult {
  die: number;
  modifier: number;
  total: number;
  dc: number;
  success: boolean;
  critical: boolean;
  /** The ability the action tested, or null when the scene named none. */
  stat: Stat | null;
  /** The part of the modifier the model awarded for improvisation, in -2..3. */
  improvisation: number;
  /** Every die rolled; two entries when a Flourish granted advantage. */
  rolls: number[];
  flourish: boolean;
  /** The model's one-line note on the action's coherence or cleverness. */
  note: string;
}

export interface GameState {
  uuid: string;
  mode: GameMode;
  heroName: string;
  scenarioDescription: string;
  characterDescription: string;
  boundaries?: ContentBoundaries;
  items: Item[];
  coins?: number;
  health?: number;
  maxHealth?: number;
  isGameOver?: boolean;
  shop?: ShopItem[];
  /** Improvisation score banked across the run. */
  flair?: number;
  maxFlair?: number;
  /** Flair needed for each Flourish charge. */
  flairPerFlourish?: number;
  /** Unspent Flourish charges, each buying advantage on one roll. */
  flourishes?: number;
  maxFlourishes?: number;
  /** The legend title earned by the run's Flair, set when the run ends. */
  epilogueTitle?: string | null;
  maxRerolls: number;
  /** Adventure rerolls spent so far. */
  currentRerolls: number;
  /** True when the server will accept a reroll of the failed check. */
  canReroll: boolean;
  characterOptionSetId: string;
  characters?: string[];
  /** Ability scores per hero option, index-aligned with `characters`. */
  characterStats?: Stats[];
  stats?: Stats | null;
  currentFloor: number;
  maxFloors: number;
  adventureText?: string;
  encounterType?: 'text' | 'combat';
  options?: string[];
  optionStats?: (Stat | null)[];
  isGameComplete?: boolean;
  lastOutcome?: string;
  lastChoice?: string;
  lastOutcomeSuccess?: boolean;
  /** Health the last resolved action cost; null until an action resolves. */
  lastDamage?: number | null;
  lastRoll?: RollResult | null;
  /** The discarded roll when the last check was rerolled; null otherwise. */
  rerolledFrom?: RollResult | null;
  difficulty?: number | null;
  eventRarity?: Rarity | null;
  encounterResolved?: boolean;
  /** Decorative scene background for the current encounter, when one matched. */
  encounterImageId?: string | null;
  encounterImageAlt?: string | null;
  encounterImageUrl?: string | null;
  /**
   * Prefilled GitHub issue form when no scene image matched. Nothing is filed
   * automatically; the player opens the form and submits it on GitHub.
   */
  encounterImageRequestUrl?: string | null;
}

/** A compact local reference to a run that can be continued from landing. */
export interface RecentRun {
  uuid: string;
  heroName: string;
  mode: GameMode;
  currentFloor: number;
  maxFloors: number;
  updatedAt: number;
}

/** A 429 that comes from an exhausted quota rather than a short burst limit. */
export interface RateLimitNotice {
  scope: string;
  message: string;
  /** True when a personal provider key can bypass the exhausted quota. */
  recoverable: boolean;
}

export interface GameContextType {
  gameState: GameState | null;
  gameMode: GameMode;
  currentScreen: 'landing' | 'setup' | 'loading' | 'character' | 'adventure' | 'defeat';
  /** End of a short burst cooldown; null when no timed lockout applies. */
  rateLimitedUntil: number | null;
  /** Exhausted quota explanation; does not block the player with a countdown. */
  quotaNotice: RateLimitNotice | null;
  /** The caller-supplied provider credential, or null for the shared demo key. */
  byok: ByokSettings | null;
  /** True when the credential is kept in this tab's session storage. */
  byokRemembered: boolean;
  /** Local recent-run references, newest first, capped at five. */
  recentRuns: RecentRun[];
  setGameMode: (mode: GameMode) => void;
  setCurrentScreen: (screen: GameContextType['currentScreen']) => void;
  setByok: (settings: ByokSettings | null) => void;
  setByokRemembered: (remembered: boolean) => void;
  forgetByok: () => void;
  startGame: (options: GameOptions) => Promise<void>;
  setGameState: (state: GameState) => void;
  selectCharacter: (index: number) => Promise<void>;
  makeChoice: (choice: string, useFlourish?: boolean) => Promise<boolean>;
  nextFloor: () => Promise<boolean>;
  /** Reroll the failed adventure check; resolves false when rejected. */
  rerollCheck: () => Promise<boolean>;
  /** Buy a catalog item by its id; resolves false when the purchase is rejected. */
  purchaseItem: (itemId: string) => Promise<boolean>;
  /** Use an owned item by its id; resolves false when the use is rejected. */
  useItem: (itemId: string) => Promise<boolean>;
  /** Resume a local recent run through GET /api/games/{id}. */
  continueRun: (uuid: string) => Promise<boolean>;
  /** Forget one local recent run without touching the server. */
  forgetRun: (uuid: string) => void;
  startOver: () => void;
}
