import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { LandingScreen } from './LandingScreen';
import type { Budget, GameContextType, TokenBudget } from '../../types/game';

const context = vi.hoisted(() => ({ game: null as unknown }));
const getBudget = vi.hoisted(() => vi.fn());

vi.mock('../../contexts/GameContext', () => ({
  useGame: () => context.game,
}));

vi.mock('../../utils/api', () => ({
  gameApi: { getBudget },
}));

const budget = (overrides: Partial<Budget> = {}): Budget => ({
  enabled: true,
  source: 'server',
  limit: 5,
  used: 2,
  remaining: 3,
  resetsAt: 1_700_000_000,
  provider: null,
  tokens: {
    enabled: false,
    limit: 0,
    used: 0,
    remaining: null,
    estimatedRuns: null,
  },
  ...overrides,
});

const tokenBudget = (overrides: Partial<TokenBudget> = {}): TokenBudget => ({
  enabled: true,
  limit: 200_000,
  used: 2_000,
  remaining: 198_000,
  estimatedRuns: 3,
  ...overrides,
});

const makeContext = (overrides: Partial<GameContextType> = {}): GameContextType => ({
  gameState: null,
  gameMode: 'fantasy',
  currentScreen: 'landing',
  rateLimitedUntil: null,
  byok: null,
  byokRemembered: false,
  setByok: vi.fn(),
  setByokRemembered: vi.fn(),
  forgetByok: vi.fn(),
  setGameMode: vi.fn(),
  setCurrentScreen: vi.fn(),
  startGame: vi.fn().mockResolvedValue(undefined),
  setGameState: vi.fn(),
  selectCharacter: vi.fn(),
  makeChoice: vi.fn().mockResolvedValue(true),
  nextFloor: vi.fn().mockResolvedValue(true),
  rerollCheck: vi.fn().mockResolvedValue(true),
  purchaseItem: vi.fn().mockResolvedValue(true),
  startOver: vi.fn(),
  ...overrides,
});

const renderScreen = (overrides: Partial<GameContextType> = {}) => {
  context.game = makeContext(overrides);
  return render(<LandingScreen />);
};

describe('LandingScreen budget', () => {
  beforeEach(() => {
    context.game = null;
    getBudget.mockReset();
  });

  it('shows the shared calls left today', async () => {
    getBudget.mockResolvedValue(budget());

    renderScreen();

    expect(await screen.findByTestId('budget-indicator')).toHaveTextContent(
      '3 demo calls left today'
    );
    expect(screen.getByTestId('budget-note')).toHaveTextContent(
      'Shared installation budget; resets at midnight UTC.'
    );
    expect(getBudget).toHaveBeenCalledTimes(1);
  });

  it('shows an empty gauge when no shared budget is configured', async () => {
    getBudget.mockResolvedValue(budget({ enabled: false, remaining: null }));

    renderScreen();

    expect(await screen.findByTestId('lantern-gauge')).toBeInTheDocument();
    expect(screen.getByTestId('budget-indicator')).toHaveTextContent(
      'No shared demo budget is configured on this server.'
    );
  });

  it('uses the provider quota when it is lower than the server budget', async () => {
    getBudget.mockResolvedValue(
      budget({
        source: 'both',
        used: 1,
        remaining: 2,
        provider: {
          remainingRequests: 2,
          limitRequests: 30,
          resetRequests: '2m59s',
          remainingTokens: 150000,
        },
      })
    );

    renderScreen();

    expect(await screen.findByTestId('budget-indicator')).toHaveTextContent(
      '2 demo calls left today'
    );
    expect(screen.getByTestId('budget-note')).toHaveTextContent(
      "The model provider's shared, org-wide quota is lower right now."
    );
  });

  it('says so when no free calls are left and closes the free gauge', async () => {
    getBudget.mockResolvedValue(budget({ used: 5, remaining: 0 }));

    renderScreen();

    expect(await screen.findByTestId('free-provider-status')).toHaveTextContent(
      'No demo calls left today'
    );
    expect(await screen.findByLabelText('OpenAI key')).toBeInTheDocument();
    expect(screen.queryByTestId('lantern-budget')).not.toBeInTheDocument();
  });

  it('shows the lantern for the token budget', async () => {
    getBudget.mockResolvedValue(budget({ tokens: tokenBudget() }));

    renderScreen();

    const lantern = await screen.findByTestId('lantern-budget');
    expect(lantern).toHaveTextContent(
      'The lantern has oil for about 3 more runs.'
    );
    expect(screen.getByTestId('lantern-note')).toHaveTextContent(
      'Shared demo fuel; resets at midnight UTC.'
    );
    const gauge = screen.getByTestId('lantern-gauge');
    expect(gauge).toHaveAttribute('aria-valuemin', '0');
    expect(gauge).toHaveAttribute('aria-valuemax', '200000');
    expect(gauge).toHaveAttribute('aria-valuenow', '198000');
    expect(screen.queryByTestId('budget-indicator')).not.toBeInTheDocument();
  });

  it('gives the lantern a low-fuel voice', async () => {
    getBudget.mockResolvedValue(
      budget({
        tokens: tokenBudget({ used: 190_000, remaining: 10_000, estimatedRuns: 0 }),
      })
    );

    renderScreen();

    expect(await screen.findByTestId('lantern-copy')).toHaveTextContent(
      'The lantern is guttering — not enough oil for another full run.'
    );
  });

  it('says the lantern is out at zero tokens', async () => {
    getBudget.mockResolvedValue(
      budget({
        tokens: tokenBudget({ used: 200_000, remaining: 0, estimatedRuns: 0 }),
      })
    );

    renderScreen();

    expect(await screen.findByTestId('free-provider-status')).toHaveTextContent(
      'No demo fuel left today'
    );
    expect(await screen.findByLabelText('OpenAI key')).toBeInTheDocument();
    expect(screen.queryByTestId('lantern-budget')).not.toBeInTheDocument();
  });

  it('falls back to the percentage when there is no run estimate', async () => {
    getBudget.mockResolvedValue(
      budget({
        tokens: tokenBudget({
          used: 76_000,
          remaining: 124_000,
          estimatedRuns: null,
        }),
      })
    );

    renderScreen();

    expect(await screen.findByTestId('lantern-copy')).toHaveTextContent(
      "The lantern is at 62% of today's fuel."
    );
  });

  it('hides the indicator when the budget request fails', async () => {
    getBudget.mockRejectedValue(new Error('offline'));

    renderScreen();

    await screen.findByText('Enter the dungeon');
    expect(screen.queryByTestId('budget-indicator')).not.toBeInTheDocument();
  });

  it('refreshes after a rate limit', async () => {
    getBudget.mockResolvedValue(budget());
    const { rerender } = renderScreen();
    await screen.findByTestId('budget-indicator');

    getBudget.mockResolvedValue(budget({ used: 4, remaining: 1 }));
    context.game = makeContext({ rateLimitedUntil: Date.now() + 1_000 });
    rerender(<LandingScreen />);

    expect(await screen.findByTestId('budget-indicator')).toHaveTextContent(
      '1 demo call left today'
    );
    expect(getBudget).toHaveBeenCalledTimes(2);
  });

  it('offers a personal key when the shared token budget is spent', async () => {
    getBudget.mockResolvedValue(
      budget({ tokens: tokenBudget({ remaining: 0, estimatedRuns: 0 }) })
    );

    renderScreen();

    expect(await screen.findByTestId('byok-exhausted-note')).toHaveTextContent(
      'no fuel left today'
    );
    expect(screen.getByTestId('byok-disclosure')).toHaveTextContent(
      'It is not stored.'
    );
    expect(screen.getByLabelText('OpenAI key')).toBeInTheDocument();
  });
});
