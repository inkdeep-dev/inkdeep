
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
  maxRerolls: number;
  currentRerolls: number;
  scenarioOptionSetId: string;
  characterOptionSetId: string;
  scenarios?: string[];
  characters?: string[];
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
  lastRoll?: RollResult | null;
  difficulty?: number | null;
  eventRarity?: Rarity | null;
  encounterResolved?: boolean;
}

export interface GameContextType {
  gameState: GameState | null;
  gameMode: GameMode;
  currentScreen: 'landing' | 'setup' | 'loading' | 'scenario' | 'character' | 'adventure';
  rateLimitedUntil: number | null;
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
  startOver: () => void;
}
