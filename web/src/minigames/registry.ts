import { FallingCoins } from './FallingCoins';
import type { MinigameDefinition } from './types';

/**
 * Every minigame the wait-time host may show.
 *
 * Adding a game means adding a definition here; the request flow and the host
 * never name a game directly. Rotation walks this list in order, so a new game
 * is picked up as soon as it is appended.
 */
export const MINIGAMES: MinigameDefinition[] = [
  {
    id: 'falling-coins',
    name: 'Falling Coins',
    description:
      'Tap the coins as they fall, or press Space to scoop one up.',
    durationMs: 5_000,
    component: FallingCoins,
  },
];

/**
 * Pick the game after `lastId`, wrapping around the registry.
 *
 * Rotation rather than randomness keeps every game reachable in a session and
 * makes the choice predictable in tests.
 */
export function nextMinigame(lastId: string | null): MinigameDefinition {
  const index = MINIGAMES.findIndex((game) => game.id === lastId);
  return MINIGAMES[(index + 1) % MINIGAMES.length];
}
