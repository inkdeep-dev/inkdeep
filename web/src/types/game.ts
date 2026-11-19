
export type GameMode = 'fantasy' | 'fun';

export interface GameOptions {
  mode: GameMode;
  heroName: string;
}

export interface GameState {
  uuid: string;
  mode: GameMode;
  heroName: string;
  scenarioDescription: string;
  characterDescription: string;
  maxRerolls: number;
  currentRerolls: number;
  scenarioOptionSetId: string;
  characterOptionSetId: string;
  scenarios?: string[];
  characters?: string[];
  currentFloor: number;
  maxFloors: number;
  adventureText?: string;
  encounterType?: 'text' | 'combat';
  options?: string[];
  isGameComplete?: boolean;
  lastOutcome?: string;
  lastChoice?: string;
  lastOutcomeSuccess?: boolean;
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
