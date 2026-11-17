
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
  scenarios?: string[];
  characters?: string[];
  currentFloor: number;
  maxFloors: number;
  adventureText?: string;
  encounterType?: 'text' | 'combat';
  options?: string[];
  isGameComplete?: boolean;
}

export interface GameContextType {
  gameState: GameState | null;
  gameMode: GameMode;
  currentScreen: 'landing' | 'setup' | 'loading' | 'scenario' | 'character' | 'adventure';
  setGameMode: (mode: GameMode) => void;
  setCurrentScreen: (screen: GameContextType['currentScreen']) => void;
  startGame: (options: GameOptions) => void;
  setGameState: (state: GameState) => void;
  rerollScenarios: () => void;
  rerollCharacters: () => void;
  selectScenario: (index: number) => void;
  selectCharacter: (index: number) => void;
  makeChoice: (choice: string) => void;
  nextFloor: () => void;
}
