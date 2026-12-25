import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { GameContainer } from './GameContainer';
import type { GameContextType } from '../types/game';

const context = vi.hoisted(() => ({ game: null as unknown }));

vi.mock('../contexts/GameContext', () => ({
  useGame: () => context.game,
}));

const contextFor = (screenName: GameContextType['currentScreen']): GameContextType => ({
  gameState: null,
  gameMode: 'fantasy',
  currentScreen: screenName,
  rateLimitedUntil: null,
  quotaNotice: null,
  byok: null,
  byokRemembered: false,
  recentRuns: [],
  setGameMode: vi.fn(),
  setCurrentScreen: vi.fn(),
  startGame: vi.fn(),
  setGameState: vi.fn(),
  selectCharacter: vi.fn(),
  makeChoice: vi.fn(),
  nextFloor: vi.fn(),
  rerollCheck: vi.fn(),
  purchaseItem: vi.fn(),
  useItem: vi.fn(),
  continueRun: vi.fn(),
  forgetRun: vi.fn(),
  startOver: vi.fn(),
});

describe('GameContainer', () => {
  beforeEach(() => {
    context.game = null;
  });

  it('moves focus to the main landmark when the screen changes', () => {
    context.game = contextFor('landing');
    const { rerender } = render(<GameContainer />);
    const main = screen.getByRole('main');
    expect(main).not.toHaveFocus();

    context.game = contextFor('setup');
    rerender(<GameContainer />);

    expect(screen.getByRole('main')).toHaveFocus();
  });
});
