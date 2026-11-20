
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

export interface Item {
  id: string;
  name: string;
  description: string;
  rarity: Rarity;
  kind: ItemKind;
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

export interface GameOptions {
  mode: GameMode;
  heroName: string;
}

export interface RollResult {
  die: number;
  modifier: number;
  total: number;
  dc: number;
  success: boolean;
  critical: boolean;
}

export interface GameState {
  uuid: string;
  mode: GameMode;
  heroName: string;
  scenarioDescription: string;
  characterDescription: string;
  items: Item[];
  coins?: number;
  health?: number;
  maxHealth?: number;
  isGameOver?: boolean;
  shop?: ShopItem[];
  maxRerolls: number;
  currentRerolls: number;
  scenarioOptionSetId: string;
  characterOptionSetId: string;
  scenarios?: string[];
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
  difficulty?: number | null;
  eventRarity?: Rarity | null;
  encounterResolved?: boolean;
}

export interface GameContextType {
  gameState: GameState | null;
  gameMode: GameMode;
  currentScreen: 'landing' | 'setup' | 'loading' | 'scenario' | 'character' | 'adventure' | 'defeat';
  rateLimitedUntil: number | null;
  /** True while an adventure action is in flight; drives the minigame host. */
  isWaiting: boolean;
  setGameMode: (mode: GameMode) => void;
  setCurrentScreen: (screen: GameContextType['currentScreen']) => void;
  startGame: (options: GameOptions) => Promise<void>;
  setGameState: (state: GameState) => void;
  rerollScenarios: () => Promise<void>;
  rerollCharacters: () => Promise<void>;
  selectScenario: (index: number) => Promise<void>;
  selectCharacter: (index: number) => Promise<void>;
  makeChoice: (choice: string) => Promise<boolean>;
  nextFloor: () => Promise<boolean>;
  /** Buy a catalog item by its id; resolves false when the purchase is rejected. */
  purchaseItem: (itemId: string) => Promise<boolean>;
  startOver: () => void;
  /** Report coins collected during a wait; they are banked when the request ends. */
  collectMinigameCoins: (count?: number) => void;
}
