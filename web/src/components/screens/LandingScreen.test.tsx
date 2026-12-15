import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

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

describe('LandingScreen demo vigil', () => {
  beforeEach(() => {
    context.game = null;
    getBudget.mockReset();
  });

  it('burns a candle per eighth of the token pool and states the share', async () => {
    getBudget.mockResolvedValue(budget({ tokens: tokenBudget() }));

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      "This instance's token pool is 99% full — about 3 more runs."
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '8');
    expect(screen.getByTestId('vigil-status')).toHaveTextContent(
      'Refills at midnight UTC, and on restart.'
    );
    expect(getBudget).toHaveBeenCalledTimes(1);
  });

  it('makes the last fifth unmistakable', async () => {
    getBudget.mockResolvedValue(
      budget({
        tokens: tokenBudget({ used: 180_000, remaining: 20_000, estimatedRuns: 1 }),
      })
    );

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      "This instance's token pool is 10% full — about 1 more run."
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '1');
  });

  it('keeps one candle for a remainder that rounds below one percent', async () => {
    getBudget.mockResolvedValue(
      budget({
        tokens: tokenBudget({ used: 199_999, remaining: 1, estimatedRuns: 0 }),
      })
    );

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      "<1% of this instance's token pool is left — not enough left for a full run."
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '1');
  });

  it('drops the run clause when the server gives no estimate', async () => {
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

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      "This instance's token pool is 62% full."
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '5');
  });

  it('puts every candle out when the pool is spent and opens the key picker', async () => {
    getBudget.mockResolvedValue(
      budget({
        tokens: tokenBudget({ used: 200_000, remaining: 0, estimatedRuns: 0 }),
      })
    );

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      "This instance's token pool is spent. The provider's own quota still applies."
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '0');
    expect(await screen.findByTestId('byok-exhausted-note')).toHaveTextContent(
      'Use your own key to keep playing.'
    );
    expect(screen.getByLabelText('OpenAI key')).toBeInTheDocument();
  });

  it('states the call budget when the server does not meter tokens', async () => {
    getBudget.mockResolvedValue(budget());

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      '3 of 5 demo calls are left today.'
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '5');
  });

  it('describes the lower provider quota and drops the midnight line', async () => {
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

    const status = await screen.findByTestId('vigil-status');
    expect(status).toHaveTextContent('The shared key has 2 of 30 requests left.');
    expect(status).toHaveTextContent(
      'Reported by the model provider; refills in about 3 min.'
    );
    expect(status).not.toHaveTextContent('midnight');
  });

  it('names a missing shared budget without inventing a share', async () => {
    getBudget.mockResolvedValue(budget({ enabled: false, remaining: null }));

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      'No shared demo budget is kept on this server.'
    );
    expect(screen.queryByTestId('vigil-candles')).not.toBeInTheDocument();
    expect(screen.getByTestId('vigil-status')).toHaveTextContent(
      'Use your own key below.'
    );
  });

  it('renders nothing after a failed request and still lets the player enter', async () => {
    getBudget.mockRejectedValue(new Error('offline'));

    const setCurrentScreen = vi.fn();
    renderScreen({ setCurrentScreen });

    await screen.findByText('Enter the dungeon');
    await waitFor(() =>
      expect(screen.queryByTestId('demo-vigil')).not.toBeInTheDocument()
    );

    screen.getByRole('button', { name: 'Enter the dungeon' }).click();
    expect(setCurrentScreen).toHaveBeenCalledWith('setup');
  });

  it('scopes the demo status to the shared key', async () => {
    getBudget.mockResolvedValue(budget({ tokens: tokenBudget() }));

    renderScreen();
    expect(await screen.findByTestId('vigil-statement')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Your own key/ }));
    expect(screen.queryByTestId('demo-vigil')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Free demo key/ }));
    expect(screen.getByTestId('demo-vigil')).toBeInTheDocument();
  });

  it('keeps one polite live region and refreshes it after a rate limit', async () => {
    getBudget.mockResolvedValue(budget());

    const { rerender } = renderScreen();
    await screen.findByTestId('vigil-status');

    const status = screen.getByTestId('vigil-status');
    expect(status).toHaveAttribute('aria-live', 'polite');
    expect(status).toHaveAttribute('aria-atomic', 'true');
    expect(screen.getAllByRole('status')).toHaveLength(1);

    getBudget.mockResolvedValue(budget({ used: 4, remaining: 1 }));
    context.game = makeContext({ rateLimitedUntil: Date.now() + 1_000 });
    rerender(<LandingScreen />);

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      '1 of 5 demo calls are left today.'
    );
    expect(screen.getByTestId('vigil-status')).toBe(status);
    expect(getBudget).toHaveBeenCalledTimes(2);
  });
});

describe('LandingScreen release colophon', () => {
  beforeEach(() => {
    getBudget.mockReset();
    getBudget.mockResolvedValue(budget());
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it('links the built release tag to its release notes', async () => {
    vi.stubEnv('VITE_APP_VERSION', 'v0.4.1');
    vi.stubEnv('VITE_REPO_URL', 'https://github.com/inkdeep-dev/inkdeep');

    renderScreen();
    await screen.findByTestId('vigil-status');

    const link = screen.getByRole('link', { name: 'Release v0.4.1' });
    expect(link).toHaveTextContent('v0.4.1');
    expect(link).toHaveAttribute(
      'href',
      'https://github.com/inkdeep-dev/inkdeep/releases/tag/v0.4.1'
    );
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  });

  it.each(['', '   '])('renders no version when the build tag is blank (%j)', async (value) => {
    vi.stubEnv('VITE_APP_VERSION', value);

    renderScreen();
    await screen.findByTestId('vigil-status');

    expect(screen.queryByRole('link', { name: /^Release / })).not.toBeInTheDocument();
    expect(screen.queryByText(/^v\d/)).not.toBeInTheDocument();
  });

  it('keeps the tag as text when outbound links are disabled', async () => {
    vi.stubEnv('VITE_APP_VERSION', 'v0.4.1');
    vi.stubEnv('VITE_REPO_URL', '');

    renderScreen();
    await screen.findByTestId('vigil-status');

    expect(screen.getByText('v0.4.1')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Release v0.4.1' })).not.toBeInTheDocument();
  });
});
