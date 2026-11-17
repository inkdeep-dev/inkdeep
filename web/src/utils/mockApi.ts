
import { GameOptions, GameState } from '../types/game';

// Mock data for scenarios and characters
const mockScenarios = {
  fantasy: [
    "You find yourself at the entrance of an ancient, crumbling tower. Dark energy radiates from within, and you can hear the faint whisper of forgotten spells echoing through the corridors.",
    "A mystical forest grove appears before you, where ethereal spirits dance between moonbeams and ancient runes glow softly on weathered stone circles.",
    "You stand before the gates of a shadow realm castle, where ghostly figures roam the battlements and the air crackles with arcane power."
  ],
  fun: [
    "Welcome to the Candy Castle! Rainbow bridges lead to towers made of gingerbread, and cotton candy clouds float overhead while gumdrop creatures wave hello!",
    "You've arrived at the Disco Dungeon! Neon lights flash to the beat of funky music, and dancing skeletons invite you to boogie through the colorful corridors!",
    "The Toy Factory Fortress awaits! Mechanical teddy bears guard the entrance while clockwork butterflies flutter around candy cane pillars!"
  ]
};

const mockCharacters = {
  fantasy: [
    "A mysterious Shadow Mage wrapped in dark robes, wielding forbidden magic and ancient secrets of the void.",
    "A noble Paladin of the Silver Order, bearing blessed armor and a sword that glows with divine light.",
    "An elven Ranger from the Whisperwood, master of bow and blade, friend to creatures of nature."
  ],
  fun: [
    "A cheerful Candy Wizard with a rainbow hat who casts spells using colorful lollipops and sparkly fairy dust!",
    "A bouncy Bubble Knight wearing armor made of soap bubbles, wielding a squeaky hammer of giggles!",
    "A dancing Disco Druid who transforms into party animals and heals with the power of funky beats!"
  ]
};

const mockAdventures = {
  fantasy: [
    {
      text: "You enter a dimly lit chamber where ancient suits of armor stand sentinel. Suddenly, one begins to move, its empty helmet turning toward you with a grinding of metal.",
      type: 'combat' as const,
      options: ['Attack with weapon', 'Cast defensive spell', 'Try to sneak past']
    },
    {
      text: "A wizened old hermit sits by a crackling fire, offering you a mysterious potion. His eyes gleam with hidden knowledge.",
      type: 'text' as const,
      options: ['Accept the potion', 'Ask about its effects', 'Decline politely', 'Demand to know his purpose']
    },
    {
      text: "You face a massive stone golem blocking the passage to the next floor. Its eyes glow with malevolent energy.",
      type: 'combat' as const,
      options: ['Attack the legs', 'Target the glowing eyes', 'Look for weak points']
    }
  ],
  fun: [
    {
      text: "A group of bouncing jellybean monsters blocks your path! They're wobbling menacingly but also look surprisingly cute!",
      type: 'combat' as const,
      options: ['Tickle fight!', 'Challenge to dance battle', 'Offer friendship cookies']
    },
    {
      text: "You meet a singing ice cream vendor who offers you magical frozen treats! Each flavor grants different silly powers!",
      type: 'text' as const,
      options: ['Choose bubble gum flavor', 'Pick rainbow swirl', 'Ask for the mystery flavor', 'Request a double scoop']
    },
    {
      text: "A giant teddy bear guardian appears! It's fluffy but fierce, protecting a treasure chest full of carnival prizes!",
      type: 'combat' as const,
      options: ['Challenge to pillow fight', 'Attempt bear hugs', 'Play peek-a-boo']
    }
  ]
};

// Simulate network delay
const delay = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

class MockApiClient {
  private games: Map<string, GameState> = new Map();

  private generateUUID(): string {
    return 'game_' + Math.random().toString(36).substr(2, 9);
  }

  private getRandomScenarios(mode: GameOptions['mode']): string[] {
    const scenarios = mockScenarios[mode];
    return [...scenarios].sort(() => Math.random() - 0.5);
  }

  private getRandomCharacters(mode: GameOptions['mode']): string[] {
    const characters = mockCharacters[mode];
    return [...characters].sort(() => Math.random() - 0.5);
  }

  private getRandomAdventure(mode: GameOptions['mode']) {
    const adventures = mockAdventures[mode];
    return adventures[Math.floor(Math.random() * adventures.length)];
  }

  async createGame(options: GameOptions): Promise<GameState> {
    await delay(1500); // Simulate API delay
    
    const uuid = this.generateUUID();
    const gameState: GameState = {
      uuid,
      mode: options.mode,
      heroName: options.heroName,
      scenarioDescription: '',
      characterDescription: '',
      maxRerolls: 3,
      currentRerolls: 0,
      scenarios: this.getRandomScenarios(options.mode),
      currentFloor: 1,
      maxFloors: 10
    };

    this.games.set(uuid, gameState);
    console.log('Game created:', gameState);
    return gameState;
  }

  async getGameState(uuid: string): Promise<GameState | null> {
    await delay(500);
    return this.games.get(uuid) || null;
  }

  async rerollScenarios(uuid: string): Promise<GameState> {
    await delay(1000);
    
    const game = this.games.get(uuid);
    if (!game || game.currentRerolls >= game.maxRerolls) {
      throw new Error('Cannot reroll scenarios');
    }

    const updatedGame: GameState = {
      ...game,
      scenarios: this.getRandomScenarios(game.mode),
      currentRerolls: game.currentRerolls + 1
    };

    this.games.set(uuid, updatedGame);
    console.log('Scenarios rerolled:', updatedGame);
    return updatedGame;
  }

  async rerollCharacters(uuid: string): Promise<GameState> {
    await delay(1000);
    
    const game = this.games.get(uuid);
    if (!game || game.currentRerolls >= game.maxRerolls) {
      throw new Error('Cannot reroll characters');
    }

    const updatedGame: GameState = {
      ...game,
      characters: this.getRandomCharacters(game.mode),
      currentRerolls: game.currentRerolls + 1
    };

    this.games.set(uuid, updatedGame);
    console.log('Characters rerolled:', updatedGame);
    return updatedGame;
  }

  async selectScenario(uuid: string, index: number): Promise<GameState> {
    await delay(800);
    
    const game = this.games.get(uuid);
    if (!game || !game.scenarios) {
      throw new Error('Cannot select scenario');
    }

    const updatedGame: GameState = {
      ...game,
      scenarioDescription: game.scenarios[index],
      characters: this.getRandomCharacters(game.mode),
      scenarios: undefined // Clear scenarios after selection
    };

    this.games.set(uuid, updatedGame);
    console.log('Scenario selected:', updatedGame);
    return updatedGame;
  }

  async selectCharacter(uuid: string, index: number): Promise<GameState> {
    await delay(800);
    
    const game = this.games.get(uuid);
    if (!game || !game.characters) {
      throw new Error('Cannot select character');
    }

    const adventure = this.getRandomAdventure(game.mode);
    const updatedGame: GameState = {
      ...game,
      characterDescription: game.characters[index],
      characters: undefined, // Clear characters after selection
      adventureText: adventure.text,
      encounterType: adventure.type,
      options: adventure.options
    };

    this.games.set(uuid, updatedGame);
    console.log('Character selected, adventure begins:', updatedGame);
    return updatedGame;
  }

  async makeChoice(uuid: string, choice: string): Promise<GameState> {
    await delay(1200);
    
    const game = this.games.get(uuid);
    if (!game) {
      throw new Error('Game not found');
    }

    // Simple choice resolution
    const adventure = this.getRandomAdventure(game.mode);
    const updatedGame: GameState = {
      ...game,
      adventureText: adventure.text,
      encounterType: adventure.type,
      options: adventure.options
    };

    this.games.set(uuid, updatedGame);
    console.log('Choice made:', choice, updatedGame);
    return updatedGame;
  }

  async nextFloor(uuid: string): Promise<GameState> {
    await delay(1500);
    
    const game = this.games.get(uuid);
    if (!game) {
      throw new Error('Game not found');
    }

    const nextFloor = game.currentFloor + 1;
    const isGameComplete = nextFloor > game.maxFloors;
    
    let updatedGame: GameState;
    
    if (isGameComplete) {
      updatedGame = {
        ...game,
        currentFloor: game.maxFloors,
        isGameComplete: true,
        adventureText: "Congratulations! You have conquered all 10 floors of Inkdeep and emerged victorious!",
        encounterType: 'text',
        options: ['Begin New Adventure']
      };
    } else {
      const adventure = this.getRandomAdventure(game.mode);
      updatedGame = {
        ...game,
        currentFloor: nextFloor,
        adventureText: adventure.text,
        encounterType: adventure.type,
        options: adventure.options
      };
    }

    this.games.set(uuid, updatedGame);
    console.log('Advanced to next floor:', updatedGame);
    return updatedGame;
  }
}

export const mockApi = new MockApiClient();
